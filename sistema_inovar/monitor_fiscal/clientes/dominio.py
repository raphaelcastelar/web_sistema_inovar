"""Cliente da API de integração da Domínio (Thomson Reuters / Onvio) para ERPs parceiros.

Fluxo documentado publicamente pela Domínio (central de soluções 8476, 6901 e 8536):
  1. token OAuth (client_credentials) com o Client ID/Secret do parceiro, gerado
     uma vez por dia e compartilhado por todos os clientes (o suporte avisa que
     requisições excessivas, mais de 40, bloqueiam e podem desativar a integração);
  2. a chave de API do cliente (gerada pelo escritório no Onvio para o CNPJ) é
     trocada por uma chave de integração;
  3. o XML é enviado em lote para a Escrita Fiscal;
  4. o lote é consultado até ser armazenado ou rejeitado.

Conferido no suporte (solução 8476): POST auth.thomsonreuters.com/oauth/token com
grant_type, client_id, client_secret e audience; GET activation/info e POST
activation/enable com Authorization Bearer + x-integration-key (devolve integrationKey).
ATENÇÃO: envio do XML e consulta do lote não constam da página pública; os endereços
e campos seguem a documentação conhecida e serão confirmados com o Postman do programa
de parceiros. Tudo é ajustável por DOMINIO_* no .env, sem mudar código. O
interpretador de respostas é tolerante e guarda o JSON bruto em EnvioDominio.resposta.
"""
import json
import logging
import re
from dataclasses import dataclass, field

from datetime import timedelta

import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from ..seguranca import criptografar, descriptografar

logger = logging.getLogger(__name__)

SITUACAO_ARMAZENADO = 'armazenado'
SITUACAO_PROCESSANDO = 'processando'
SITUACAO_ERRO = 'erro'


class DominioError(Exception):
    """Erro da integração com a Domínio. Nunca contém chaves ou segredos."""


class DominioNaoConfiguradoError(DominioError):
    """Credenciais de parceiro ausentes no servidor."""


class DominioComunicacaoError(DominioError):
    """Falha transitória (rede, timeout, 5xx, 429): pode ser tentada de novo."""


class DominioRejeicaoError(DominioError):
    """A Domínio recusou a requisição (chave inválida, empresa não habilitada, XML recusado)."""

    def __init__(self, mensagem, http_status=None, resposta=None):
        super().__init__(mensagem)
        self.http_status = http_status
        self.resposta = resposta or {}


@dataclass
class RetornoEnvio:
    identificador: str
    situacao: str
    mensagem: str = ''
    resposta: dict = field(default_factory=dict)


def _cfg(nome, padrao=''):
    return getattr(settings, f'DOMINIO_{nome}', padrao) or padrao


def credenciais_configuradas():
    return bool(_cfg('CLIENT_ID') and _cfg('CLIENT_SECRET'))


def _timeout():
    return int(_cfg('TIMEOUT', 60))


def _json(resposta):
    try:
        return resposta.json()
    except ValueError:
        return {'texto': (resposta.text or '')[:2000]}


def _mensagem(dados):
    """Extrai uma mensagem legível das variações comuns de corpo de erro."""
    if not isinstance(dados, dict):
        return str(dados)[:500]
    for chave in ('message', 'mensagem', 'error_description', 'detail', 'title', 'error', 'texto'):
        valor = dados.get(chave)
        if isinstance(valor, str) and valor.strip():
            return valor.strip()[:500]
    for chave in ('errors', 'erros'):
        valor = dados.get(chave)
        if isinstance(valor, list) and valor:
            return '; '.join(_mensagem(v) if isinstance(v, dict) else str(v) for v in valor)[:500]
    status = dados.get('status')
    if isinstance(status, dict):
        return _mensagem(status)
    return ''


def _requisitar(metodo, url, **kwargs):
    try:
        resposta = requests.request(metodo, url, timeout=_timeout(), **kwargs)
    except requests.RequestException as exc:
        raise DominioComunicacaoError(f'Falha de comunicação com a Domínio: {exc.__class__.__name__}.') from exc
    if resposta.status_code == 429 or resposta.status_code >= 500:
        raise DominioComunicacaoError(
            f'A Domínio respondeu HTTP {resposta.status_code}. ' + (_mensagem(_json(resposta)) or 'Tente mais tarde.')
        )
    if resposta.status_code >= 400:
        dados = _json(resposta)
        raise DominioRejeicaoError(
            f'Domínio recusou (HTTP {resposta.status_code}): {_mensagem(dados) or "sem detalhes"}',
            resposta.status_code, dados,
        )
    return resposta


# --- Token do parceiro ------------------------------------------------------------


def obter_token(forcar=False):
    """Token OAuth do parceiro, guardado cifrado no banco e reaproveitado até perto de expirar.

    A Domínio orienta gerar o token uma vez por dia; por isso ele não fica só em memória
    (a rotina roda em processos separados do servidor web).
    """
    from ..models import TokenDominio

    if not credenciais_configuradas():
        raise DominioNaoConfiguradoError(
            'Credenciais de parceiro da Domínio não configuradas (DOMINIO_CLIENT_ID e DOMINIO_CLIENT_SECRET).'
        )
    agora = timezone.now()
    with transaction.atomic():
        registro = TokenDominio.objects.select_for_update().filter(pk=1).first()
        if registro and not forcar and registro.expira_em > agora:
            return descriptografar(registro.token_cifrado).decode()
        dados = {'grant_type': 'client_credentials', 'client_id': _cfg('CLIENT_ID'),
                 'client_secret': _cfg('CLIENT_SECRET')}
        if _cfg('AUDIENCE'):
            dados['audience'] = _cfg('AUDIENCE')
        auth = (_cfg('CLIENT_ID'), _cfg('CLIENT_SECRET')) if _cfg('TOKEN_BASIC_AUTH', False) else None
        resposta = _requisitar('POST', _cfg('URL_TOKEN'), data=dados, auth=auth)
        corpo = _json(resposta)
        token = corpo.get('access_token') if isinstance(corpo, dict) else None
        if not token:
            raise DominioRejeicaoError('A Domínio não devolveu um token de acesso.', resposta.status_code, {})
        validade = int(corpo.get('expires_in') or 86400)
        TokenDominio.objects.update_or_create(pk=1, defaults={
            'token_cifrado': criptografar(token.encode()),
            'expira_em': agora + timedelta(seconds=max(60, validade - 600)),
        })
        return token


def invalidar_token():
    from ..models import TokenDominio
    TokenDominio.objects.filter(pk=1).delete()


def _cabecalhos(chave):
    return {'Authorization': f'Bearer {obter_token()}', 'x-integration-key': chave}


# --- Chave de integração ------------------------------------------------------------


RE_CNPJ = re.compile(r'\d{14}')


def _procurar(corpo, chaves):
    """Primeiro valor de texto cujo nome de campo contém um dos termos (busca em profundidade)."""
    if isinstance(corpo, dict):
        for nome, valor in corpo.items():
            if isinstance(valor, (str, int)) and any(t in str(nome).lower() for t in chaves):
                return str(valor)
        for valor in corpo.values():
            achado = _procurar(valor, chaves)
            if achado:
                return achado
    if isinstance(corpo, list):
        for valor in corpo:
            achado = _procurar(valor, chaves)
            if achado:
                return achado
    return ''


def consultar_chave(chave_cliente):
    """Confirma a chave do cliente (activation/info): escritório, CNPJ e nome do cliente.

    Nomes de campos ainda não confirmados: a busca é tolerante e devolve o JSON bruto.
    """
    resposta = _requisitar('GET', _cfg('URL_INFO_CHAVE'), headers=_cabecalhos(chave_cliente))
    corpo = _json(resposta)
    cnpj = re.sub(r'\D', '', _procurar(corpo, ('cnpj', 'federalid', 'document', 'inscricao')))
    return {
        'cnpj': cnpj if RE_CNPJ.fullmatch(cnpj or '') else '',
        'cliente': _procurar(corpo, ('clientname', 'companyname', 'cliente', 'empresa', 'client'))[:200],
        'escritorio': _procurar(corpo, ('accountingoffice', 'accountant', 'escritorio', 'office', 'contador'))[:200],
        'bruto': corpo if isinstance(corpo, dict) else {},
    }


def gerar_chave_integracao(chave_cliente):
    """Troca a chave do cliente (gerada no Onvio) pela chave de integração usada nos envios."""
    resposta = _requisitar('POST', _cfg('URL_ATIVACAO'), headers=_cabecalhos(chave_cliente))
    corpo = _json(resposta)
    if isinstance(corpo, dict):
        for nome in ('integrationKey', 'integration_key', 'chaveIntegracao', 'key'):
            if corpo.get(nome):
                return str(corpo[nome])
    raise DominioRejeicaoError('A Domínio não devolveu a chave de integração.', resposta.status_code, corpo)


# --- Envio e consulta -----------------------------------------------------------------


def _identificador(corpo):
    if not isinstance(corpo, dict):
        return ''
    for nome in ('id', 'batchId', 'loteId', 'protocolo', 'identificador'):
        if corpo.get(nome):
            return str(corpo[nome])
    return ''


def interpretar_situacao(corpo):
    """Reduz a resposta do lote a armazenado/processando/erro.

    Tolerante às variações (status como texto, código ou objeto). Na dúvida devolve
    "processando" para a consulta ser repetida, nunca "armazenado".
    """
    if not isinstance(corpo, dict):
        return SITUACAO_PROCESSANDO, ''
    status = corpo.get('status', corpo.get('situacao', ''))
    mensagem = _mensagem(corpo)
    if isinstance(status, dict):
        mensagem = _mensagem(status) or mensagem
        status = status.get('code', status.get('codigo', status.get('status', '')))
    texto = str(status).strip().lower()
    if texto in {'stored', 'processed', 'success', 'sucesso', 'armazenado', 'processado', 'concluido', 'concluído', 'done'}:
        return SITUACAO_ARMAZENADO, mensagem
    if texto in {'error', 'erro', 'failed', 'falha', 'rejected', 'rejeitado', 'invalid', 'invalido', 'inválido'}:
        return SITUACAO_ERRO, mensagem or 'Lote rejeitado pela Domínio.'
    arquivos = corpo.get('filesExpanded') or corpo.get('files') or corpo.get('arquivos') or []
    if isinstance(arquivos, list) and arquivos:
        situacoes = [interpretar_situacao(a)[0] for a in arquivos if isinstance(a, dict)]
        if situacoes and all(s == SITUACAO_ARMAZENADO for s in situacoes):
            return SITUACAO_ARMAZENADO, mensagem
        if any(s == SITUACAO_ERRO for s in situacoes):
            erros = [interpretar_situacao(a)[1] for a in arquivos if isinstance(a, dict)]
            return SITUACAO_ERRO, '; '.join(e for e in erros if e)[:500] or 'Arquivo rejeitado pela Domínio.'
    return SITUACAO_PROCESSANDO, mensagem


def enviar_xml(chave_integracao, nome_arquivo, xml):
    """Envia um XML para a Escrita Fiscal. Devolve o identificador do lote."""
    conteudo = xml.encode('utf-8') if isinstance(xml, str) else xml
    resposta = _requisitar(
        'POST', _cfg('URL_ENVIO'), headers=_cabecalhos(chave_integracao),
        files={'file[]': (nome_arquivo, conteudo, 'application/xml')},
        data={'query': json.dumps({'boxeFile': False})},
    )
    corpo = _json(resposta)
    identificador = _identificador(corpo)
    if not identificador:
        raise DominioRejeicaoError('A Domínio aceitou o envio mas não devolveu o identificador do lote.',
                                   resposta.status_code, corpo)
    situacao, mensagem = interpretar_situacao(corpo)
    return RetornoEnvio(identificador, situacao, mensagem, corpo if isinstance(corpo, dict) else {})


def consultar_lote(chave_integracao, identificador):
    resposta = _requisitar('GET', _cfg('URL_CONSULTA').format(id=identificador), headers=_cabecalhos(chave_integracao))
    corpo = _json(resposta)
    situacao, mensagem = interpretar_situacao(corpo)
    return RetornoEnvio(identificador, situacao, mensagem, corpo if isinstance(corpo, dict) else {})
