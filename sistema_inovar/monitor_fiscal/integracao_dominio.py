"""Envio dos XMLs capturados à Escrita Fiscal da Domínio.

Fluxo: documento elegível -> EnvioDominio "pendente" (fila) -> envio do XML -> "enviado"
-> consulta do lote -> "armazenado" ou "erro". Falhas transitórias voltam para a fila
com espera crescente; recusas da Domínio viram "erro" com o motivo e geram alerta.
"""
import logging
import re
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from . import alertas as modulo_alertas
from . import constantes as c
from .auditoria_log import registrar
from .clientes import dominio as api
from .models import DocumentoFiscal, EnvioDominio, IntegracaoDominio
from .seguranca import criptografar, descriptografar, sha256_hex

logger = logging.getLogger(__name__)

MAX_TENTATIVAS = 8
ESPERA_CHAVE_COM_ERRO = timedelta(hours=6)
CLASSIFICACOES_VALIDAS = {valor for valor, _ in DocumentoFiscal.CLASSIFICACAO_CHOICES} - {'outros'}
# Tipos aceitos pela API da Domínio entre os que o Monitor Fiscal captura (MDF-e não é aceito).
TIPOS_ACEITOS = {c.TIPO_NFE, c.TIPO_NFSE, c.TIPO_CTE}
RE_CHAVE = re.compile(r'^[A-Za-z0-9._\-]{8,200}$')


class ConfiguracaoInvalidaError(ValueError):
    pass


# --- Configuração --------------------------------------------------------------------


def salvar_configuracao(empresa, dados, usuario=None):
    """Cria ou atualiza a integração. A chave só é trocada quando informada."""
    integracao = IntegracaoDominio.objects.filter(empresa=empresa).first()
    chave = str(dados.get('chave') or '').strip()
    if integracao is None and not chave:
        raise ConfiguracaoInvalidaError('Informe a chave de API gerada no Onvio para esta empresa.')
    if chave and not RE_CHAVE.match(chave):
        raise ConfiguracaoInvalidaError('Chave de API inválida: copie a chave completa gerada no Onvio.')

    classificacoes = dados.get('classificacoes')
    if classificacoes is not None:
        if not isinstance(classificacoes, list) or not set(classificacoes) <= CLASSIFICACOES_VALIDAS:
            raise ConfiguracaoInvalidaError('Tipos de documento inválidos.')

    antes = _resumo(integracao) if integracao else {}
    if integracao is None:
        integracao = IntegracaoDominio(empresa=empresa)
    if chave:
        integracao.chave_cifrada = criptografar(chave.encode())
        integracao.chave_final = chave[-4:]
        integracao.chave_integracao_cifrada = None
        integracao.situacao = 'pendente'
        integracao.ultimo_erro = ''
        integracao.validada_em = None
    for campo in ('ativo', 'envio_automatico'):
        if campo in dados:
            setattr(integracao, campo, bool(dados[campo]))
    if classificacoes is not None:
        integracao.classificacoes = classificacoes
    if 'data_inicial' in dados:
        integracao.data_inicial = dados['data_inicial'] or None
    integracao.atualizado_por = usuario if getattr(usuario, 'pk', None) else None
    integracao.save()
    registrar(usuario, empresa, 'dominio_configuracao', detalhes={'chave_trocada': bool(chave)},
              antes=antes, depois=_resumo(integracao))
    return integracao


def _resumo(integracao):
    return {
        'ativo': integracao.ativo, 'envio_automatico': integracao.envio_automatico,
        'classificacoes': integracao.classificacoes, 'chave_final': integracao.chave_final,
        'data_inicial': str(integracao.data_inicial or ''),
    }


def _marcar_erro_chave(integracao, mensagem):
    integracao.situacao = 'erro'
    integracao.ultimo_erro = mensagem[:1000]
    integracao.chave_integracao_cifrada = None
    integracao.save(update_fields=['situacao', 'ultimo_erro', 'chave_integracao_cifrada', 'atualizado_em'])
    modulo_alertas.registrar_alerta(
        tipo='falha_dominio', prioridade='alta', empresa=integracao.empresa,
        chave=f'dominio_chave:{integracao.empresa_id}:{timezone.localdate():%Y%m%d}',
        titulo=f'Domínio: chave de API com problema ({integracao.empresa.nome})'[:200],
        mensagem=f'{mensagem} Gere uma nova chave no Onvio (API > Chave) e cadastre-a no Monitor Fiscal.',
    )


def validar_chave(integracao, usuario=None):
    """Confere a chave (escritório/CNPJ) e troca pela chave de integração. Devolve (ok, mensagem)."""
    chave_cliente = descriptografar(integracao.chave_cifrada).decode()
    detalhe = ''
    try:
        info = api.consultar_chave(chave_cliente)
        cnpj_empresa = re.sub(r'\D', '', integracao.empresa.cnpj or '')
        if info['cnpj'] and cnpj_empresa and info['cnpj'][:8] != cnpj_empresa[:8]:
            raise api.DominioRejeicaoError(
                f'A chave pertence ao CNPJ {info["cnpj"]}, não ao da empresa ({cnpj_empresa}). '
                'Gere a chave no Onvio para o CNPJ correto.')
        partes = [p for p in (info['escritorio'] and f'escritório {info["escritorio"]}',
                              info['cliente'] and f'cliente {info["cliente"]}') if p]
        detalhe = f' ({", ".join(partes)})' if partes else ''
        chave_integracao = api.gerar_chave_integracao(chave_cliente)
    except api.DominioRejeicaoError as exc:
        _marcar_erro_chave(integracao, str(exc))
        registrar(usuario, integracao.empresa, 'dominio_validar_chave', resultado='falha', detalhes={'erro': str(exc)})
        return False, str(exc)
    integracao.chave_integracao_cifrada = criptografar(chave_integracao.encode())
    integracao.situacao = 'ativa'
    integracao.ultimo_erro = ''
    integracao.validada_em = timezone.now()
    integracao.save(update_fields=['chave_integracao_cifrada', 'situacao', 'ultimo_erro', 'validada_em', 'atualizado_em'])
    registrar(usuario, integracao.empresa, 'dominio_validar_chave')
    return True, f'Chave validada na Domínio{detalhe}.'


def _chave_integracao(integracao):
    if not integracao.chave_integracao_cifrada:
        ok, mensagem = validar_chave(integracao)
        if not ok:
            raise api.DominioRejeicaoError(mensagem)
    return descriptografar(integracao.chave_integracao_cifrada).decode()


# --- Elegibilidade e fila ------------------------------------------------------------


def motivo_inelegivel(documento, integracao):
    """Por que o documento não pode ir à Domínio (None = pode)."""
    if integracao is None:
        return 'Empresa sem chave da Domínio cadastrada.'
    if not integracao.ativo:
        return 'Integração com a Domínio desativada para a empresa.'
    if documento.ambiente not in settings.DOMINIO_AMBIENTES_DOCUMENTO:
        return 'Documento de homologação (sem valor fiscal).'
    if documento.tipo_documento not in TIPOS_ACEITOS:
        return f'{documento.get_tipo_documento_display()} não é aceito pela Domínio.'
    if documento.situacao_xml != 'completo' or not documento.xml_completo:
        return 'XML completo ainda não disponível (só o resumo).'
    if documento.situacao_fiscal == 'denegado':
        return 'Documento denegado.'
    if documento.classificacao not in integracao.classificacoes_efetivas:
        return f'Tipo "{documento.get_classificacao_display()}" não está marcado para envio.'
    referencia = documento.data_emissao.date() if documento.data_emissao else None
    if integracao.data_inicial and referencia and referencia < integracao.data_inicial:
        return f'Emitido antes da data inicial de envio ({integracao.data_inicial:%d/%m/%Y}).'
    return None


def enfileirar(documentos, usuario=None, origem='manual', reenviar=False):
    """Coloca documentos na fila. Devolve {'enfileirados': n, 'ignorados': [{id, numero, motivo}]}."""
    integracoes = {}
    enfileirados, ignorados = 0, []
    agora = timezone.now()
    for doc in documentos:
        if doc.empresa_id not in integracoes:
            integracoes[doc.empresa_id] = IntegracaoDominio.objects.filter(empresa_id=doc.empresa_id).first()
        motivo = motivo_inelegivel(doc, integracoes[doc.empresa_id])
        envio = EnvioDominio.objects.filter(documento=doc).first()
        if motivo is None and envio is not None:
            if envio.situacao in ('pendente', 'enviado'):
                motivo = 'Já está na fila ou aguardando confirmação.'
            elif envio.situacao == 'armazenado' and not reenviar:
                motivo = 'Já armazenado na Domínio.'
        if motivo:
            ignorados.append({'id': doc.pk, 'numero': doc.numero, 'motivo': motivo})
            continue
        EnvioDominio.objects.update_or_create(documento=doc, defaults={
            'empresa_id': doc.empresa_id, 'situacao': 'pendente', 'origem': origem, 'tentativas': 0,
            'proxima_tentativa': agora, 'mensagem': '', 'identificador_lote': '',
            'solicitado_por': usuario if getattr(usuario, 'pk', None) else None,
        })
        enfileirados += 1
    if enfileirados and origem == 'manual':
        empresas = {d.empresa for d in documentos}
        registrar(usuario, next(iter(empresas)) if len(empresas) == 1 else None, 'dominio_enfileirar',
                  detalhes={'enfileirados': enfileirados, 'ignorados': len(ignorados), 'reenviar': reenviar})
    return {'enfileirados': enfileirados, 'ignorados': ignorados}


def enfileirar_automatico():
    """Coloca na fila os documentos novos das empresas com envio automático."""
    total = 0
    for integracao in IntegracaoDominio.objects.filter(ativo=True, envio_automatico=True).exclude(situacao='erro'):
        filtro = Q(empresa_id=integracao.empresa_id, ambiente__in=settings.DOMINIO_AMBIENTES_DOCUMENTO,
                   tipo_documento__in=TIPOS_ACEITOS, situacao_xml='completo',
                   classificacao__in=integracao.classificacoes_efetivas, envio_dominio__isnull=True)
        if integracao.data_inicial:
            filtro &= Q(data_emissao__date__gte=integracao.data_inicial)
        documentos = list(DocumentoFiscal.objects.filter(filtro).exclude(situacao_fiscal='denegado')[:1000])
        total += enfileirar(documentos, origem='automatico')['enfileirados']
    return total


# --- Envio e confirmação -----------------------------------------------------------


def _nome_arquivo(documento):
    return f'{documento.tipo_documento}-{(documento.chave or str(documento.pk))[:60]}.xml'


def _reagendar(envio, mensagem):
    envio.tentativas += 1
    if envio.tentativas >= MAX_TENTATIVAS:
        envio.situacao = 'erro'
        envio.mensagem = f'{mensagem} (desistiu após {envio.tentativas} tentativas)'[:2000]
        envio.proxima_tentativa = None
    else:
        envio.mensagem = mensagem[:2000]
        envio.proxima_tentativa = timezone.now() + min(timedelta(minutes=5 * 2 ** (envio.tentativas - 1)),
                                                       timedelta(hours=6))
    envio.save()


def _alertar_recusa(envio, mensagem):
    modulo_alertas.registrar_alerta(
        tipo='falha_dominio', prioridade='normal', empresa=envio.empresa, documento=envio.documento,
        chave=f'dominio_envio:{envio.pk}:{envio.tentativas}:{envio.atualizado_em:%Y%m%d%H%M}',
        titulo=f'Domínio recusou {envio.documento.get_tipo_documento_display()} {envio.documento.numero}'[:200],
        mensagem=mensagem,
    )


def _enviar(envio, chave_integracao):
    doc = envio.documento
    try:
        retorno = api.enviar_xml(chave_integracao, _nome_arquivo(doc), doc.xml_completo)
    except api.DominioComunicacaoError as exc:
        _reagendar(envio, str(exc))
        return 'reagendado'
    except api.DominioRejeicaoError as exc:
        if exc.http_status == 401:
            api.invalidar_token()
            _reagendar(envio, 'Token da Domínio expirado; será renovado na próxima tentativa.')
            return 'reagendado'
        envio.situacao, envio.mensagem, envio.resposta = 'erro', str(exc)[:2000], exc.resposta
        envio.tentativas += 1
        envio.proxima_tentativa = None
        envio.save()
        _alertar_recusa(envio, str(exc))
        return 'erro'
    agora = timezone.now()
    envio.identificador_lote = retorno.identificador
    envio.hash_xml = doc.hash_xml or sha256_hex(doc.xml_completo)
    envio.resposta = retorno.resposta
    envio.enviado_em = agora
    envio.tentativas += 1
    envio.mensagem = retorno.mensagem[:2000]
    envio.proxima_tentativa = agora + timedelta(minutes=2)
    if retorno.situacao == api.SITUACAO_ARMAZENADO:
        envio.situacao, envio.confirmado_em, envio.proxima_tentativa = 'armazenado', agora, None
    elif retorno.situacao == api.SITUACAO_ERRO:
        envio.situacao, envio.proxima_tentativa = 'erro', None
    else:
        envio.situacao = 'enviado'
    envio.save()
    if envio.situacao == 'erro':
        _alertar_recusa(envio, envio.mensagem)
    return envio.situacao


def processar_fila(limite=None):
    """Envia os pendentes vencidos. Devolve contagem por resultado."""
    limite = limite or settings.DOMINIO_ENVIOS_POR_EXECUCAO
    resultado = {}
    agora = timezone.now()
    pendentes = (EnvioDominio.objects.select_related('documento', 'empresa')
                 .filter(situacao='pendente').filter(Q(proxima_tentativa__isnull=True) | Q(proxima_tentativa__lte=agora))
                 .order_by('proxima_tentativa', 'id')[:limite])
    chaves = {}
    for envio in pendentes:
        if envio.empresa_id not in chaves:
            integracao = IntegracaoDominio.objects.filter(empresa_id=envio.empresa_id).first()
            try:
                if integracao is None or not integracao.ativo:
                    raise api.DominioRejeicaoError('Integração com a Domínio desativada ou removida.')
                chaves[envio.empresa_id] = _chave_integracao(integracao)
            except api.DominioNaoConfiguradoError:
                raise
            except api.DominioComunicacaoError as exc:
                chaves[envio.empresa_id] = exc
            except api.DominioRejeicaoError as exc:
                chaves[envio.empresa_id] = exc
        chave = chaves[envio.empresa_id]
        if isinstance(chave, api.DominioComunicacaoError):
            _reagendar(envio, str(chave))
            situacao = 'reagendado'
        elif isinstance(chave, api.DominioRejeicaoError):
            envio.mensagem = f'Chave da Domínio com problema: {chave}'[:2000]
            envio.proxima_tentativa = timezone.now() + ESPERA_CHAVE_COM_ERRO
            envio.save(update_fields=['mensagem', 'proxima_tentativa', 'atualizado_em'])
            situacao = 'aguardando_chave'
        else:
            situacao = _enviar(envio, chave)
        resultado[situacao] = resultado.get(situacao, 0) + 1
    return resultado


def consultar_enviados(limite=None):
    """Confirma os lotes enviados. Devolve contagem por resultado."""
    limite = limite or settings.DOMINIO_ENVIOS_POR_EXECUCAO
    resultado = {}
    agora = timezone.now()
    enviados = (EnvioDominio.objects.select_related('documento', 'empresa')
                .filter(situacao='enviado').filter(Q(proxima_tentativa__isnull=True) | Q(proxima_tentativa__lte=agora))
                .order_by('proxima_tentativa', 'id')[:limite])
    for envio in enviados:
        integracao = IntegracaoDominio.objects.filter(empresa_id=envio.empresa_id).first()
        try:
            if integracao is None:
                raise api.DominioRejeicaoError('Integração removida.')
            retorno = api.consultar_lote(_chave_integracao(integracao), envio.identificador_lote)
        except api.DominioNaoConfiguradoError:
            raise
        except api.DominioError as exc:
            envio.mensagem = f'Consulta do lote: {exc}'[:2000]
            envio.proxima_tentativa = timezone.now() + timedelta(minutes=30)
            envio.save(update_fields=['mensagem', 'proxima_tentativa', 'atualizado_em'])
            resultado['falha_consulta'] = resultado.get('falha_consulta', 0) + 1
            continue
        envio.resposta = retorno.resposta
        envio.mensagem = retorno.mensagem[:2000]
        if retorno.situacao == api.SITUACAO_ARMAZENADO:
            envio.situacao, envio.confirmado_em, envio.proxima_tentativa = 'armazenado', timezone.now(), None
        elif retorno.situacao == api.SITUACAO_ERRO:
            envio.situacao, envio.proxima_tentativa = 'erro', None
        else:
            idade = timezone.now() - (envio.enviado_em or timezone.now())
            envio.proxima_tentativa = timezone.now() + (timedelta(minutes=5) if idade < timedelta(hours=1)
                                                         else timedelta(hours=1))
        envio.save()
        if envio.situacao == 'erro':
            _alertar_recusa(envio, envio.mensagem or 'Lote rejeitado pela Domínio.')
        resultado[envio.situacao] = resultado.get(envio.situacao, 0) + 1
    return resultado


def executar_rotina():
    """Rotina periódica: fila automática, envio e confirmação."""
    if not api.credenciais_configuradas():
        return {'configurado': False}
    with transaction.atomic():
        enfileirados = enfileirar_automatico()
    return {
        'configurado': True,
        'enfileirados': enfileirados,
        'envio': processar_fila(),
        'confirmacao': consultar_enviados(),
    }


# --- Conciliação ---------------------------------------------------------------------


def conciliacao(empresas, competencia=None):
    """Por empresa: documentos elegíveis capturados x situação na Domínio."""
    linhas = []
    for integracao in IntegracaoDominio.objects.filter(empresa__in=empresas).select_related('empresa'):
        docs = DocumentoFiscal.objects.filter(
            empresa_id=integracao.empresa_id, ambiente__in=settings.DOMINIO_AMBIENTES_DOCUMENTO,
            tipo_documento__in=TIPOS_ACEITOS, classificacao__in=integracao.classificacoes_efetivas,
        ).exclude(situacao_fiscal='denegado')
        if integracao.data_inicial:
            docs = docs.filter(data_emissao__date__gte=integracao.data_inicial)
        if competencia:
            docs = docs.filter(data_emissao__year=competencia.year, data_emissao__month=competencia.month)
        totais = docs.aggregate(
            capturados=Count('id'),
            sem_xml=Count('id', filter=~Q(situacao_xml='completo')),
            nao_enviados=Count('id', filter=Q(situacao_xml='completo', envio_dominio__isnull=True)),
            na_fila=Count('id', filter=Q(envio_dominio__situacao='pendente')),
            enviados=Count('id', filter=Q(envio_dominio__situacao='enviado')),
            armazenados=Count('id', filter=Q(envio_dominio__situacao='armazenado')),
            erros=Count('id', filter=Q(envio_dominio__situacao='erro')),
            cancelados_armazenados=Count('id', filter=Q(envio_dominio__situacao='armazenado',
                                                        situacao_fiscal='cancelado')),
        )
        linhas.append({'empresa': integracao.empresa_id, 'empresa_nome': integracao.empresa.nome,
                       'situacao_chave': integracao.situacao, **totais})
    return linhas
