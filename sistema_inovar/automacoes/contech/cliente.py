"""Cliente REST do Contech Agent (http://127.0.0.1:8010/api/v1 na mesma Droplet).

Contrato: automacoes/contrato/openapi.json (cópia versionada do openapi.json real).

Regras:
- toda chamada tem timeout (CONTECH_AGENT_TIMEOUT);
- retentativa automática só em leituras (GET), em falha de comunicação, 5xx ou 429;
- 429 respeita Retry-After (até CONTECH_AGENT_MAX_RETRY_AFTER segundos; acima disso, desiste);
- POST /jobs nunca é repetido aqui: quem repete é a rotina de reconciliação, com a mesma
  Idempotency-Key (o Contech devolve a mesma tarefa, com Idempotent-Replay: true);
- os logs não levam a chave, corpos nem dados pessoais: só método, caminho, HTTP,
  duração e X-Correlation-Id.
"""
import logging
import time
import uuid
from dataclasses import dataclass, field

import requests
from django.conf import settings
from requests.structures import CaseInsensitiveDict
from django.core.cache import cache

logger = logging.getLogger(__name__)

# Substituível nos testes, para não esperar de verdade.
_dormir = time.sleep

# Disjuntor: depois de uma falha de comunicação, as chamadas falham na hora por alguns
# segundos, para as telas do Inovar não ficarem presas em timeouts. /health não passa por ele.
CHAVE_FORA_DO_AR = 'automacoes:contech_fora_do_ar'
SEGUNDOS_FORA_DO_AR = 30


class ContechErro(Exception):
    """Erro da integração. Nunca contém a chave de API."""

    tipo = 'erro'

    def __init__(self, mensagem, *, codigo='', http_status=None, detalhes=None, correlation_id='',
                 retry_after=None):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.codigo = codigo
        self.http_status = http_status
        self.detalhes = detalhes or {}
        self.correlation_id = correlation_id
        self.retry_after = retry_after


class ContechNaoConfigurado(ContechErro):
    tipo = 'nao_configurado'


class ContechIndisponivel(ContechErro):
    """Timeout, falha de conexão ou HTTP 5xx: transitório."""

    tipo = 'comunicacao'


class ContechLimite(ContechErro):
    """HTTP 429."""

    tipo = 'limite_requisicoes'


class ContechAutenticacao(ContechErro):
    """HTTP 401/403: chave inválida ou sem o escopo necessário."""

    tipo = 'autenticacao'


class ContechNaoEncontrado(ContechErro):
    tipo = 'nao_encontrado'


class ContechConflito(ContechErro):
    """HTTP 409: Idempotency-Key reutilizada com outro conteúdo, ou transição de estado inválida."""

    tipo = 'conflito'


class ContechValidacao(ContechErro):
    """HTTP 422: dados recusados ou automação indisponível."""

    tipo = 'validacao'


class ContechRespostaInvalida(ContechErro):
    tipo = 'resposta_invalida'


@dataclass
class Resposta:
    dados: object
    http_status: int
    correlation_id: str = ''
    # CaseInsensitiveDict do requests: o Contech envia os nomes em minúsculas (content-type, ...).
    cabecalhos: CaseInsensitiveDict = field(default_factory=CaseInsensitiveDict)
    conteudo: bytes = b''


def _cfg(nome, padrao=None):
    return getattr(settings, f'CONTECH_AGENT_{nome}', padrao)


def habilitado():
    return bool(_cfg('ENABLED', False))


def configurado():
    return habilitado() and bool(_cfg('BASE_URL')) and bool(_cfg('API_KEY'))


def webhook_configurado():
    return bool(_cfg('WEBHOOK_SECRET'))


def _url(caminho):
    return str(_cfg('BASE_URL', '')).rstrip('/') + caminho


def _json(resposta):
    try:
        return resposta.json()
    except ValueError:
        return None


def _erro_contech(dados):
    """Formato do Contech: {"error": {"code", "message", "details"}}.

    Erros de validação do FastAPI vêm como {"detail": [...]} (HTTP 422).
    """
    if isinstance(dados, dict) and isinstance(dados.get('error'), dict):
        erro = dados['error']
        return (str(erro.get('code') or ''), str(erro.get('message') or '')[:500],
                erro.get('details') if isinstance(erro.get('details'), dict) else {})
    if isinstance(dados, dict) and 'detail' in dados:
        detalhe = dados['detail']
        if isinstance(detalhe, list):
            itens = []
            for item in detalhe[:10]:
                if isinstance(item, dict):
                    local = '.'.join(str(p) for p in item.get('loc', []) if p not in ('body',))
                    itens.append({'campo': local, 'mensagem': str(item.get('msg', ''))[:200]})
            return 'VALIDATION_ERROR', 'dados recusados pela validação', {'campos': itens}
        return 'VALIDATION_ERROR', str(detalhe)[:500], {}
    return '', '', {}


def _retry_after(resposta):
    valor = resposta.headers.get('Retry-After', '')
    try:
        return max(0, int(float(valor)))
    except (TypeError, ValueError):
        return None


def _levantar(resposta, correlation_id):
    dados = _json(resposta)
    codigo, mensagem, detalhes = _erro_contech(dados)
    status = resposta.status_code
    kwargs = {'codigo': codigo, 'http_status': status, 'detalhes': detalhes, 'correlation_id': correlation_id}
    mensagem = mensagem or f'HTTP {status}'
    if status == 429:
        raise ContechLimite(mensagem, retry_after=_retry_after(resposta), **kwargs)
    if status >= 500:
        raise ContechIndisponivel(mensagem, **kwargs)
    if status in (401, 403):
        raise ContechAutenticacao(mensagem, **kwargs)
    if status == 404:
        raise ContechNaoEncontrado(mensagem, **kwargs)
    if status == 409:
        raise ContechConflito(mensagem, **kwargs)
    if status == 422:
        raise ContechValidacao(mensagem, **kwargs)
    raise ContechErro(mensagem, **kwargs)


def requisitar(metodo, caminho, *, params=None, json=None, cabecalhos=None, autenticar=True, binario=False,
               correlation_id=None):
    """Faz a chamada e devolve Resposta. GET é repetido em falhas transitórias."""
    if not habilitado() or not _cfg('BASE_URL'):
        raise ContechNaoConfigurado('Integração com o serviço de automação desativada.')
    if autenticar and not _cfg('API_KEY'):
        raise ContechNaoConfigurado('Chave de API do serviço de automação não configurada.')

    correlation_id = correlation_id or f'inovar-{uuid.uuid4()}'
    headers = {'X-Correlation-Id': correlation_id, 'Accept': '*/*' if binario else 'application/json'}
    if autenticar:
        headers['Authorization'] = f'Bearer {_cfg("API_KEY")}'
    headers.update(cabecalhos or {})

    if caminho != '/health' and cache.get(CHAVE_FORA_DO_AR):
        raise ContechIndisponivel('O serviço de automação não respondeu há pouco.', codigo='COMMUNICATION_ERROR',
                                  correlation_id=correlation_id)

    try:
        return _executar(metodo, caminho, params, json, headers, binario, correlation_id)
    except ContechIndisponivel:
        cache.set(CHAVE_FORA_DO_AR, True, SEGUNDOS_FORA_DO_AR)
        raise


def _executar(metodo, caminho, params, json, headers, binario, correlation_id):
    leitura = metodo.upper() == 'GET'
    tentativas = 1 + (max(0, int(_cfg('GET_RETRIES', 2) or 0)) if leitura else 0)
    timeout = float(_cfg('TIMEOUT', 15) or 15)
    espera_maxima = int(_cfg('MAX_RETRY_AFTER', 5) or 0)

    for tentativa in range(1, tentativas + 1):
        inicio = time.monotonic()
        try:
            resposta = requests.request(metodo, _url(caminho), params=params, json=json, headers=headers,
                                        timeout=timeout)
        except requests.RequestException as exc:
            logger.warning('contech %s %s falhou (%s) cid=%s tentativa=%s', metodo, caminho,
                           exc.__class__.__name__, correlation_id, tentativa)
            erro = ContechIndisponivel('O serviço de automação não respondeu.', codigo='COMMUNICATION_ERROR',
                                       correlation_id=correlation_id)
            if tentativa < tentativas:
                _dormir(min(2 ** (tentativa - 1), 4))
                continue
            raise erro from exc

        duracao = int((time.monotonic() - inicio) * 1000)
        cid = resposta.headers.get('X-Correlation-Id', correlation_id)[:64]
        logger.info('contech %s %s -> %s em %sms cid=%s', metodo, caminho, resposta.status_code, duracao, cid)
        if resposta.status_code < 400:
            cache.delete(CHAVE_FORA_DO_AR)
            if binario:
                return Resposta(None, resposta.status_code, cid, resposta.headers, resposta.content)
            dados = _json(resposta)
            if dados is None and resposta.status_code != 204:
                raise ContechRespostaInvalida('Resposta do serviço de automação não é JSON.',
                                              http_status=resposta.status_code, correlation_id=cid)
            return Resposta(dados, resposta.status_code, cid, resposta.headers)
        try:
            _levantar(resposta, cid)
        except (ContechIndisponivel, ContechLimite) as erro:
            if tentativa >= tentativas:
                raise
            espera = erro.retry_after if isinstance(erro, ContechLimite) else min(2 ** (tentativa - 1), 4)
            if espera is not None and espera > espera_maxima:
                raise
            _dormir(espera or 1)
    raise ContechIndisponivel('O serviço de automação não respondeu.')  # pragma: no cover


# --- Validação das respostas ----------------------------------------------------------


def _exigir_dict(dados, campos, contexto):
    if not isinstance(dados, dict):
        raise ContechRespostaInvalida(f'Resposta inesperada do serviço de automação ({contexto}).')
    faltando = [c for c in campos if c not in dados]
    if faltando:
        raise ContechRespostaInvalida(f'Resposta do serviço de automação sem {", ".join(faltando)} ({contexto}).')
    return dados


def _exigir_lista(dados, campos, contexto):
    if not isinstance(dados, list):
        raise ContechRespostaInvalida(f'Resposta inesperada do serviço de automação ({contexto}).')
    for item in dados:
        _exigir_dict(item, campos, contexto)
    return dados


# --- Endpoints ---------------------------------------------------------------------------


def health():
    return _exigir_dict(requisitar('GET', '/health', autenticar=False).dados, ['status'], 'health')


def capacidades():
    return _exigir_dict(requisitar('GET', '/capabilities').dados, [], 'capabilities')


def catalogo():
    dados = _exigir_dict(requisitar('GET', '/automations').dados, ['items'], 'automations')
    return _exigir_lista(dados['items'], ['type', 'access', 'status'], 'automations')


def criar_job(corpo, chave_idempotencia):
    """POST /jobs. Devolve (dados, replay, correlation_id). Não repete sozinho."""
    resposta = requisitar('POST', '/jobs', json=corpo, cabecalhos={'Idempotency-Key': str(chave_idempotencia)})
    dados = _exigir_dict(resposta.dados, ['jobId', 'status'], 'jobs')
    replay = str(resposta.cabecalhos.get('Idempotent-Replay', '')).lower() == 'true'
    return dados, replay, resposta.correlation_id


def job(job_id):
    return _exigir_dict(requisitar('GET', f'/jobs/{job_id}').dados, ['id', 'status'], 'job')


def passos(job_id):
    return _exigir_lista(requisitar('GET', f'/jobs/{job_id}/steps').dados, ['seq', 'name', 'status'], 'steps')


def eventos_job(job_id, apos_seq=0):
    return _exigir_lista(requisitar('GET', f'/jobs/{job_id}/events', params={'afterSeq': int(apos_seq)}).dados,
                         ['id', 'jobId', 'seq', 'type', 'status'], 'events')


def eventos(desde=None, limite=500):
    params = {'limit': limite}
    if desde:
        params['since'] = desde.isoformat()
    return _exigir_lista(requisitar('GET', '/events', params=params).dados,
                         ['id', 'jobId', 'seq', 'type', 'status', 'createdAt'], 'events')


def resultado(job_id):
    return _exigir_dict(requisitar('GET', f'/jobs/{job_id}/result').dados, ['jobId', 'status'], 'result')


def aprovacoes(job_id):
    return _exigir_lista(requisitar('GET', f'/jobs/{job_id}/approvals').dados, ['id', 'status'], 'approvals')


def evidencias(job_id):
    return _exigir_lista(requisitar('GET', f'/jobs/{job_id}/evidence').dados, ['id', 'mime'], 'evidence')


def arquivo_evidencia(job_id, evidencia_id):
    resposta = requisitar('GET', f'/jobs/{job_id}/evidence/{evidencia_id}', binario=True)
    return resposta.conteudo, resposta.cabecalhos.get('Content-Type', 'application/octet-stream')


def uso_job(job_id):
    return _exigir_dict(requisitar('GET', f'/jobs/{job_id}/usage').dados, [], 'usage')


def uso(desde=None, ate=None):
    params = {}
    if desde:
        params['since'] = desde.isoformat()
    if ate:
        params['until'] = ate.isoformat()
    return _exigir_dict(requisitar('GET', '/usage', params=params).dados, [], 'usage')


def aprovar(job_id, approval_id, proposal_hash, decidido_por, motivo=None):
    corpo = {'approvalId': approval_id, 'proposalHash': proposal_hash, 'decidedBy': decidido_por[:200]}
    if motivo:
        corpo['reason'] = motivo[:2000]
    return _exigir_dict(requisitar('POST', f'/jobs/{job_id}/approve', json=corpo).dados, ['status'], 'approve')


def rejeitar(job_id, approval_id, proposal_hash, decidido_por, motivo=None):
    corpo = {'approvalId': approval_id, 'proposalHash': proposal_hash, 'decidedBy': decidido_por[:200]}
    if motivo:
        corpo['reason'] = motivo[:2000]
    return _exigir_dict(requisitar('POST', f'/jobs/{job_id}/reject', json=corpo).dados, ['status'], 'reject')


def pausar(job_id):
    return _exigir_dict(requisitar('POST', f'/jobs/{job_id}/pause').dados, ['status'], 'pause')


def retomar(job_id):
    return _exigir_dict(requisitar('POST', f'/jobs/{job_id}/resume').dados, ['status'], 'resume')


def cancelar(job_id, motivo=None, solicitado_por=None):
    corpo = {'reason': (motivo or None) and motivo[:2000], 'requestedBy': (solicitado_por or None) and solicitado_por[:200]}
    return _exigir_dict(requisitar('POST', f'/jobs/{job_id}/cancel', json=corpo).dados, ['status'], 'cancel')


def modelos():
    dados = requisitar('GET', '/templates').dados
    return _exigir_lista(dados, ['id', 'name', 'version'], 'templates')
