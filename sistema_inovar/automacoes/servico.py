"""Regras da integração: pedidos, eventos, aprovações, notificações e reconciliação.

O Contech é a fonte da verdade do estado. Todo evento (webhook ou polling) passa por
aplicar_evento, que ordena por sequence: um evento antigo nunca sobrescreve um estado
mais novo.
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from . import cadastro_dominio, catalogo, esquema, estados, mensagens
from .auditoria import registrar
from .contech import cliente
from .models import (
    ConfiguracaoIntegracao, DecisaoAprovacao, EventoWebhook, SolicitacaoAutomacao, VinculoDominio,
)
from .permissoes import empresas_acessiveis, tem_permissao

logger = logging.getLogger(__name__)

SEGUNDOS_ENTRE_SINCRONIZACOES = 5
MINUTOS_REENVIO = 30


class SolicitacaoRecusada(Exception):
    """Pedido recusado pelo Inovar antes de chegar ao Contech."""

    def __init__(self, mensagem, *, status_http=400, erros=None, tecnico=None):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status_http = status_http
        self.erros = erros or []
        self.tecnico = tecnico or {}


def identificacao(usuario):
    """Identificação do funcionário enviada ao Contech: só o login (requestedBy/decidedBy)."""
    return (getattr(usuario, 'username', '') or f'usuario-{usuario.pk}')[:200]


def _data(valor):
    if not valor:
        return None
    if hasattr(valor, 'tzinfo'):
        return valor
    data = parse_datetime(str(valor))
    if data and timezone.is_naive(data):
        data = timezone.make_aware(data, timezone.utc)
    return data


# --- Criação do pedido -----------------------------------------------------------------


def criar_solicitacao(usuario, tipo, empresa_id=None, parametros=None, atividade_id=None, repete=None):
    if not cliente.configurado():
        raise SolicitacaoRecusada(mensagens.POR_TIPO['nao_configurado'], status_http=503)
    try:
        item = catalogo.item_por_tipo(tipo)
    except cliente.ContechErro as erro:
        raise SolicitacaoRecusada(mensagens.do_erro(erro), status_http=503, tecnico=mensagens.tecnico(erro))
    if item is None:
        raise SolicitacaoRecusada('Automação desconhecida.', status_http=404)

    avaliado = catalogo.avaliar(item, usuario)
    if avaliado['situacao'] == catalogo.EM_DESENVOLVIMENTO:
        raise SolicitacaoRecusada(f'Automação em desenvolvimento: {avaliado["motivo"]}', status_http=422)
    if not avaliado['permitida_ao_usuario']:
        raise SolicitacaoRecusada('Você não tem permissão para solicitar esta automação.', status_http=403)

    empresa = vinculo = None
    cnpj_cadastro = ''
    if cadastro_dominio.eh_cadastro(tipo):
        # Empresa nova no Domínio: não tem vínculo; os dados vêm do cadastro do Inovar.
        empresa = _empresa_para_cadastro(usuario, empresa_id)
        parametros, faltando, _avisos = cadastro_dominio.montar_parametros(empresa)
        if faltando:
            raise SolicitacaoRecusada('Cadastro da empresa incompleto no Inovar: ' + ', '.join(faltando) + '.',
                                      erros=[{'campo': '', 'mensagem': f'{c}: obrigatório'} for c in faltando])
        cnpj_cadastro = parametros['cnpj']
    elif avaliado['exige_empresa'] or empresa_id:
        if not empresa_id:
            raise SolicitacaoRecusada('Selecione a empresa.')
        empresa = empresas_acessiveis(usuario).filter(pk=empresa_id).first()
        if empresa is None:
            raise SolicitacaoRecusada('Empresa não encontrada.', status_http=404)
        vinculo = VinculoDominio.objects.filter(empresa=empresa).first()
        if vinculo is None or not vinculo.valido:
            raise SolicitacaoRecusada('Esta empresa não tem vínculo com o Domínio: configure o vínculo com o Domínio.',
                                      status_http=422)

    try:
        parametros = esquema.validar(parametros or {}, avaliado['schema'])
    except esquema.ParametrosInvalidos as erro:
        raise SolicitacaoRecusada('Parâmetros inválidos.', erros=erro.erros)

    atividade = None
    if atividade_id:
        atividade = _atividade_do_usuario(usuario, atividade_id)
        if atividade is None:
            raise SolicitacaoRecusada('Tarefa não encontrada.', status_http=404)
        if empresa and atividade.empresa_id and atividade.empresa_id != empresa.pk:
            raise SolicitacaoRecusada('A tarefa é de outra empresa.')

    with transaction.atomic():
        solicitacao = SolicitacaoAutomacao.objects.create(
            empresa=empresa, codigo_dominio=vinculo.codigo_dominio if vinculo else '',
            cnpj=vinculo.cnpj if vinculo else cnpj_cadastro, carteira=(empresa.carteira_clientes or '') if empresa else '',
            solicitante=usuario, atividade=atividade, repete=repete, tipo=tipo, titulo=avaliado['titulo'][:200],
            versao_automacao=avaliado['versao'][:20], acesso='WRITE' if catalogo.acesso_escrita(item) else 'READ',
            modo_execucao=catalogo.modo_execucao(item), experimental=avaliado['situacao'] == catalogo.EXPERIMENTAL,
            parametros=parametros,
        )
        registrar(usuario, 'solicitar', empresa=empresa, solicitacao=solicitacao,
                  detalhes={'tipo': tipo, 'parametros': parametros, 'experimental': solicitacao.experimental})
        if atividade and atividade.estado == 'a_fazer':
            atividade.estado = 'em_andamento'
            atividade.save(update_fields=['estado', 'atualizada_em'])

    enviar(solicitacao)
    return solicitacao


def _empresa_para_cadastro(usuario, empresa_id):
    if not empresa_id:
        raise SolicitacaoRecusada('Selecione a empresa que será cadastrada no Domínio.')
    empresa = empresas_acessiveis(usuario).filter(pk=empresa_id).first()
    if empresa is None:
        raise SolicitacaoRecusada('Empresa não encontrada.', status_http=404)
    vinculo = VinculoDominio.objects.filter(empresa=empresa).first()
    if vinculo is not None and vinculo.valido:
        raise SolicitacaoRecusada(f'Esta empresa já tem vínculo com o Domínio (código {vinculo.codigo_dominio}): '
                                  'não é preciso cadastrá-la.', status_http=422)
    andamento = SolicitacaoAutomacao.objects.filter(empresa=empresa, tipo=cadastro_dominio.TIPO).exclude(
        status__in=estados.TERMINAIS).first()
    if andamento is not None:
        raise SolicitacaoRecusada('Já existe um pedido de cadastro desta empresa em andamento.', status_http=409)
    return empresa


def _atividade_do_usuario(usuario, atividade_id):
    from django.db.models import Q

    from empresas.models import Atividade

    from .permissoes import eh_administrador

    qs = Atividade.objects.all()
    if not eh_administrador(usuario):
        qs = qs.filter(Q(responsavel=usuario) | (Q(compartilhados=usuario) & Q(privada=False))).distinct()
    return qs.filter(pk=atividade_id).first()


def corpo_job(solicitacao):
    corpo = {
        'externalReference': str(solicitacao.referencia),
        'automationType': solicitacao.tipo,
        'module': 'ESCRITA_FISCAL',
        'parameters': solicitacao.parametros or {},
        'executionMode': solicitacao.modo_execucao,
        'requestedBy': identificacao(solicitacao.solicitante),
    }
    if solicitacao.empresa_id:
        empresa = {'externalId': str(solicitacao.empresa_id), 'dominioCode': solicitacao.codigo_dominio,
                   'cnpj': solicitacao.cnpj}
        # Sem vínculo (cadastro de empresa nova) não há código: campos vazios não são enviados.
        corpo['company'] = {chave: valor for chave, valor in empresa.items() if valor}
    return corpo


def enviar(solicitacao):
    """POST /jobs com Idempotency-Key = referência local. Seguro repetir."""
    solicitacao.tentativas_envio += 1
    try:
        dados, replay, cid = cliente.criar_job(corpo_job(solicitacao), solicitacao.referencia)
    except (cliente.ContechIndisponivel, cliente.ContechLimite) as erro:
        # Fica em ENVIANDO: a reconciliação reenvia com a mesma chave.
        solicitacao.erro_codigo = erro.codigo or erro.tipo
        solicitacao.erro_mensagem = mensagens.do_erro(erro)
        solicitacao.correlation_id = erro.correlation_id or solicitacao.correlation_id
        solicitacao.save(update_fields=['tentativas_envio', 'erro_codigo', 'erro_mensagem', 'correlation_id',
                                        'atualizada_em'])
        return solicitacao
    except cliente.ContechErro as erro:
        solicitacao.status = estados.ERRO_ENVIO
        solicitacao.erro_codigo = (erro.codigo or erro.tipo)[:60]
        solicitacao.erro_mensagem = mensagens.do_erro(erro)
        solicitacao.correlation_id = erro.correlation_id or ''
        solicitacao.concluida_em = timezone.now()
        solicitacao.save()
        registrar(solicitacao.solicitante, 'enviar', resultado='erro', empresa=solicitacao.empresa,
                  solicitacao=solicitacao, detalhes=mensagens.tecnico(erro))
        notificar(solicitacao, 'falha')
        return solicitacao

    if solicitacao.job_id and solicitacao.job_id != dados['jobId']:
        logger.error('Contech devolveu outro jobId para a referência %s', solicitacao.referencia)
    solicitacao.job_id = str(dados['jobId'])[:64]
    if solicitacao.status == estados.ENVIANDO:
        solicitacao.status = str(dados.get('status') or estados.PENDING)[:30]
    solicitacao.enviada_em = solicitacao.enviada_em or timezone.now()
    solicitacao.erro_codigo = solicitacao.erro_mensagem = ''
    solicitacao.correlation_id = cid or ''
    solicitacao.save()
    if replay:
        logger.info('Pedido %s reaproveitado pelo Contech (Idempotent-Replay).', solicitacao.pk)
    return solicitacao


def reenviar_pendentes():
    """Pedidos que ficaram em ENVIANDO por falha de comunicação."""
    limite = timezone.now() - timedelta(minutes=MINUTOS_REENVIO)
    enviados = 0
    for solicitacao in SolicitacaoAutomacao.objects.filter(status=estados.ENVIANDO, job_id__isnull=True):
        if solicitacao.solicitada_em < limite:
            solicitacao.status = estados.ERRO_ENVIO
            solicitacao.erro_mensagem = 'O serviço de automação ficou indisponível e o pedido não foi enviado.'
            solicitacao.concluida_em = timezone.now()
            solicitacao.save()
            notificar(solicitacao, 'falha')
            continue
        enviar(solicitacao)
        enviados += 1
    return enviados


# --- Eventos -----------------------------------------------------------------------------


def normalizar_evento(evento):
    """Webhook usa sequence/occurredAt; o polling (EventOut) usa seq/createdAt."""
    return {
        'id': str(evento.get('id') or ''),
        'type': str(evento.get('type') or ''),
        'jobId': str(evento.get('jobId') or ''),
        'sequence': int(evento.get('sequence', evento.get('seq')) or 0),
        'status': str(evento.get('status') or ''),
        'data': evento.get('data') if isinstance(evento.get('data'), dict) else {},
        'occurredAt': evento.get('occurredAt') or evento.get('createdAt'),
    }


def aplicar_evento(solicitacao, evento):
    """Aplica um evento à solicitação. Devolve False se já processado (sequence antiga)."""
    evento = normalizar_evento(evento)
    efeitos = []
    with transaction.atomic():
        sol = SolicitacaoAutomacao.objects.select_for_update().get(pk=solicitacao.pk)
        if evento['jobId'] != sol.job_id or evento['sequence'] <= sol.ultima_sequencia:
            return False
        anterior = sol.status
        quando = _data(evento['occurredAt']) or timezone.now()
        dados = evento['data']
        sol.ultima_sequencia = evento['sequence']
        if evento['status']:
            sol.status = evento['status'][:30]

        if 'progress' in dados:
            try:
                progresso = max(0, min(100, int(dados['progress'])))
            except (TypeError, ValueError):
                progresso = sol.progresso
            if progresso != sol.progresso and sol.progresso > 0:
                sol.progresso_variou = True
            sol.progresso = progresso
        mensagem = dados.get('message') or dados.get('reason')
        # Sem sessão no Domínio o funcionário vê só "Aguardando conexão com o Domínio".
        if isinstance(mensagem, str) and mensagem and sol.status not in estados.AGUARDANDO_CONEXAO:
            sol.mensagem = mensagem[:300]

        if evento['type'] == 'job.approval_required' and dados.get('approvalId'):
            _guardar_proposta(sol, dados)
        if sol.status == estados.RUNNING and not sol.iniciada_em:
            sol.iniciada_em = quando
        if sol.status in estados.TERMINAIS and not sol.concluida_em:
            sol.concluida_em = quando
            if not sol.iniciada_em:
                sol.iniciada_em = sol.enviada_em
        if evento['type'] == 'job.failed':
            sol.erro_codigo = str(dados.get('code') or sol.erro_codigo)[:60]
        sol.save()

        tipo_notificacao = estados.NOTIFICACAO_POR_EVENTO.get(evento['type'])
        if tipo_notificacao:
            efeitos.append(tipo_notificacao)
        if sol.status in estados.TERMINAIS and anterior not in estados.TERMINAIS:
            efeitos.append('_terminal')
    solicitacao.refresh_from_db()

    if '_terminal' in efeitos:
        buscar_resultado(solicitacao)
    for tipo in efeitos:
        if not tipo.startswith('_'):
            notificar(solicitacao, tipo)
    return True


def _guardar_proposta(sol, dados):
    """Nova proposta substitui a anterior. A decisão antiga nunca é reaproveitada."""
    sol.approval_id = str(dados.get('approvalId'))[:64]
    sol.proposal_hash = str(dados.get('proposalHash') or '')[:128]
    sol.proposta = dados.get('proposal') if isinstance(dados.get('proposal'), dict) else {}
    sol.resumo_proposta = str(dados.get('summary') or '')[:500]
    sol.aprovacao_expira_em = _data(dados.get('expiresAt'))


def _atualizar_proposta_de_resultado(sol, pendente):
    if not isinstance(pendente, dict) or not pendente.get('id'):
        return False
    mudou = pendente['id'] != sol.approval_id or pendente.get('proposalHash') != sol.proposal_hash
    if mudou:
        sol.approval_id = str(pendente['id'])[:64]
        sol.proposal_hash = str(pendente.get('proposalHash') or '')[:128]
        sol.proposta = pendente.get('proposal') if isinstance(pendente.get('proposal'), dict) else {}
        sol.resumo_proposta = ''
        sol.aprovacao_expira_em = _data(pendente.get('expiresAt'))
    return mudou


def buscar_resultado(solicitacao):
    """GET /result: resultado, erro, writeState e aprovação pendente."""
    if not solicitacao.job_id:
        return None
    try:
        dados = cliente.resultado(solicitacao.job_id)
    except cliente.ContechErro as erro:
        logger.warning('Resultado da tarefa %s indisponível: %s', solicitacao.pk, erro.tipo)
        return None
    with transaction.atomic():
        sol = SolicitacaoAutomacao.objects.select_for_update().get(pk=solicitacao.pk)
        sol.write_state = str(dados.get('writeState') or '')[:20]
        resultado = dados.get('result') if isinstance(dados.get('result'), dict) else None
        erro = dados.get('error') if isinstance(dados.get('error'), dict) else None
        if sol.status in estados.TERMINAIS:
            sol.resultado = resultado
            sol.resultado_obtido = True
            divergencias = (resultado or {}).get('divergences')
            sol.divergencias = len(divergencias) if isinstance(divergencias, list) else 0
            sol.resumo_resultado = resumo_do_resultado(sol, resultado)[:300]
        if erro:
            sol.erro_codigo = str(erro.get('code') or sol.erro_codigo)[:60]
            sol.erro_mensagem = mensagens.do_codigo(sol.erro_codigo)[:500]
            codigo_existente = (erro.get('details') or {}).get('dominioCode') if isinstance(
                erro.get('details'), dict) else None
            if sol.erro_codigo == 'ALREADY_REGISTERED' and codigo_existente:
                sol.erro_mensagem = (f'Esta empresa já está cadastrada no Domínio com o código {codigo_existente}. '
                                     'Nada foi gravado. Configure o vínculo com esse código.')[:500]
        if sol.status == estados.WAITING_APPROVAL:
            _atualizar_proposta_de_resultado(sol, dados.get('pendingApproval'))
        sol.save()
    solicitacao.refresh_from_db()
    if solicitacao.status == estados.COMPLETED:
        _registrar_validacao_vinculo(solicitacao)
        _vincular_empresa_cadastrada(solicitacao)
    return dados


def resumo_do_resultado(sol, resultado):
    if sol.status == estados.REQUIRES_REVIEW:
        return 'Resultado incerto: confira no Domínio antes de solicitar de novo.'
    if sol.status == estados.FAILED:
        return mensagens.do_codigo(sol.erro_codigo)
    if sol.status == estados.CANCELLED:
        return 'Cancelada.'
    if not isinstance(resultado, dict):
        return ''
    if 'divergences' in resultado:
        total = len(resultado.get('divergences') or [])
        lidos = len(resultado.get('readings') or {})
        return f'{lidos} parâmetro(s) lido(s); {total} divergência(s).' if total else f'{lidos} parâmetro(s) lido(s); sem divergências.'
    if resultado.get('created') is True:
        return f'Empresa cadastrada no Domínio com o código {resultado.get("dominioCode")}; vínculo criado.'
    if resultado.get('changed') is True:
        return f'Alterado de {resultado.get("from")} para {resultado.get("to")} e conferido no Domínio.'
    if resultado.get('changed') is False:
        return 'Nenhuma alteração: o valor atual já era o solicitado.'
    if 'probe' in resultado:
        return 'Conexão com o Domínio verificada.'
    return 'Concluída.'


def _vincular_empresa_cadastrada(solicitacao):
    """Cadastro concluído e conferido no Domínio: cria o vínculo com o código atribuído."""
    if not cadastro_dominio.eh_cadastro(solicitacao.tipo) or not solicitacao.empresa_id:
        return
    resultado = solicitacao.resultado if isinstance(solicitacao.resultado, dict) else {}
    codigo = str(resultado.get('dominioCode') or '')
    if resultado.get('created') is not True or not codigo.isdigit() or len(codigo) > 10:
        return
    vinculo, _ = VinculoDominio.objects.get_or_create(
        empresa_id=solicitacao.empresa_id, defaults={'codigo_dominio': codigo, 'cnpj': solicitacao.cnpj})
    if vinculo.valido and vinculo.codigo_dominio != codigo:
        logger.warning('Cadastro %s: vínculo ativo com outro código (%s); mantido.', solicitacao.pk,
                       vinculo.codigo_dominio)
        return
    vinculo.codigo_dominio, vinculo.cnpj, vinculo.status = codigo, solicitacao.cnpj, VinculoDominio.STATUS_ATIVO
    vinculo.ultima_validacao = solicitacao.concluida_em or timezone.now()
    vinculo.validado_por_solicitacao = solicitacao
    vinculo.atualizado_por = solicitacao.solicitante
    vinculo.save()
    registrar(solicitacao.solicitante, 'configurar_vinculo', empresa=solicitacao.empresa, solicitacao=solicitacao,
              detalhes={'codigo_dominio': codigo, 'origem': 'cadastro no Domínio'})


def _registrar_validacao_vinculo(solicitacao):
    """Leitura concluída da empresa confirma o código do vínculo (o Contech confere o código na tela)."""
    if solicitacao.acesso != 'READ' or not solicitacao.empresa_id:
        return
    resultado = solicitacao.resultado or {}
    codigo_lido = (resultado.get('company') or {}).get('dominioCode') if isinstance(resultado, dict) else None
    if codigo_lido and str(codigo_lido) != solicitacao.codigo_dominio:
        return
    VinculoDominio.objects.filter(
        empresa_id=solicitacao.empresa_id, codigo_dominio=solicitacao.codigo_dominio,
        status=VinculoDominio.STATUS_ATIVO,
    ).update(ultima_validacao=solicitacao.concluida_em or timezone.now(), validado_por_solicitacao=solicitacao)


# --- Sincronização e reconciliação ------------------------------------------------------


def sincronizar_solicitacao(solicitacao, forcar=False):
    """Busca os eventos novos da tarefa (afterSeq). Usado na tela de detalhe e na reconciliação."""
    if not solicitacao.job_id or not cliente.configurado():
        return False
    agora = timezone.now()
    if (not forcar and solicitacao.sincronizada_em
            and (agora - solicitacao.sincronizada_em).total_seconds() < SEGUNDOS_ENTRE_SINCRONIZACOES):
        return False
    SolicitacaoAutomacao.objects.filter(pk=solicitacao.pk).update(sincronizada_em=agora)
    solicitacao.sincronizada_em = agora
    try:
        eventos = cliente.eventos_job(solicitacao.job_id, solicitacao.ultima_sequencia)
    except cliente.ContechErro as erro:
        logger.warning('Eventos da tarefa %s indisponíveis: %s', solicitacao.pk, erro.tipo)
        return False
    for evento in sorted(eventos, key=lambda e: e.get('seq', 0)):
        aplicar_evento(solicitacao, evento)
    solicitacao.refresh_from_db()
    if solicitacao.status in estados.TERMINAIS and not solicitacao.resultado_obtido:
        buscar_resultado(solicitacao)
    return True


def sincronizar_feed(forcar=False):
    """GET /events?since=: um único pedido para todas as tarefas da chave.

    Eventos de tarefas que não existem localmente são ignorados (isolamento).
    """
    if not cliente.configurado():
        return 0
    config = ConfiguracaoIntegracao.atual()
    agora = timezone.now()
    if (not forcar and config.eventos_consultados_em
            and (agora - config.eventos_consultados_em).total_seconds() < SEGUNDOS_ENTRE_SINCRONIZACOES):
        return 0
    ConfiguracaoIntegracao.objects.filter(pk=config.pk).update(eventos_consultados_em=agora)
    # Volta 2 s para não perder eventos com o mesmo instante; a sequence descarta repetidos.
    desde = (config.cursor_eventos - timedelta(seconds=2)) if config.cursor_eventos else agora - timedelta(days=1)
    try:
        eventos = cliente.eventos(desde)
    except cliente.ContechErro as erro:
        logger.warning('Feed de eventos indisponível: %s', erro.tipo)
        return 0
    por_job = {}
    for evento in eventos:
        por_job.setdefault(str(evento['jobId']), []).append(evento)
    aplicados = 0
    for solicitacao in SolicitacaoAutomacao.objects.filter(job_id__in=list(por_job)):
        for evento in sorted(por_job[solicitacao.job_id], key=lambda e: e.get('seq', 0)):
            aplicados += int(aplicar_evento(solicitacao, evento))
    ultimo = max((_data(e.get('createdAt')) for e in eventos if e.get('createdAt')), default=None)
    if ultimo and (not config.cursor_eventos or ultimo > config.cursor_eventos):
        ConfiguracaoIntegracao.objects.filter(pk=config.pk).update(cursor_eventos=ultimo)
    return aplicados


def reconciliar():
    """Rotina periódica: cobre webhooks perdidos e pedidos não enviados."""
    resumo = {'configurado': cliente.configurado()}
    if not resumo['configurado']:
        return resumo
    resumo['webhooks'] = processar_webhooks_pendentes()
    try:
        cliente.health()  # se o serviço voltou, fecha o disjuntor do cliente
    except cliente.ContechErro as erro:
        resumo['indisponivel'] = erro.tipo
        return resumo
    resumo['reenviados'] = reenviar_pendentes()
    resumo['eventos_feed'] = sincronizar_feed(forcar=True)
    limite = timezone.now() - timedelta(minutes=2)
    ativas = SolicitacaoAutomacao.objects.filter(status__in=estados.ATIVOS, job_id__isnull=False)
    resumo['ativas'] = 0
    for solicitacao in ativas:
        if not solicitacao.sincronizada_em or solicitacao.sincronizada_em < limite:
            sincronizar_solicitacao(solicitacao, forcar=True)
            resumo['ativas'] += 1
    sem_resultado = SolicitacaoAutomacao.objects.filter(
        status__in=estados.TERMINAIS - {estados.ERRO_ENVIO}, resultado_obtido=False, job_id__isnull=False)[:50]
    for solicitacao in sem_resultado:
        buscar_resultado(solicitacao)
    return resumo


# --- Webhooks recebidos -----------------------------------------------------------------


def processar_webhooks_pendentes():
    processados = 0
    pendentes = EventoWebhook.objects.filter(status='recebido').select_related('solicitacao').order_by(
        'job_id', 'sequencia', 'recebido_em')
    for registro in pendentes:
        processar_webhook(registro)
        processados += 1
    return processados


def processar_webhook(registro):
    try:
        if registro.solicitacao is None:
            registro.status, registro.motivo = 'ignorado', 'tarefa desconhecida'
        elif aplicar_evento(registro.solicitacao, registro.payload):
            registro.status = 'processado'
        else:
            registro.status, registro.motivo = 'ignorado', 'sequence já processada'
    except Exception:  # noqa: BLE001 - um evento com problema não pode travar a fila
        logger.exception('Falha ao processar o webhook %s', registro.event_id)
        registro.status, registro.motivo = 'erro', 'falha no processamento'
    registro.processado_em = timezone.now()
    registro.save(update_fields=['status', 'motivo', 'processado_em'])


def processar_em_segundo_plano():
    """Resposta rápida ao webhook: o processamento roda em outra thread, depois do commit."""
    import threading

    from django.db import close_old_connections

    def _rodar():
        close_old_connections()
        try:
            processar_webhooks_pendentes()
        finally:
            close_old_connections()

    threading.Thread(target=_rodar, daemon=True, name='contech-webhook').start()


# --- Aprovações e controle --------------------------------------------------------------


class AcaoRecusada(Exception):
    def __init__(self, mensagem, status_http=409, tecnico=None, proposta_atualizada=False):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status_http = status_http
        self.tecnico = tecnico or {}
        self.proposta_atualizada = proposta_atualizada


def decidir(solicitacao, usuario, aprovar, approval_id, proposal_hash, motivo=''):
    """Aprova ou rejeita exatamente a proposta exibida ao funcionário."""
    if not solicitacao.aprovacao_pendente:
        raise AcaoRecusada('Esta tarefa não está aguardando aprovação.')
    alteracoes = (solicitacao.proposta or {}).get('changes') or []
    if approval_id != solicitacao.approval_id or proposal_hash != solicitacao.proposal_hash:
        _registrar_decisao(solicitacao, usuario, aprovar, approval_id, proposal_hash, alteracoes, motivo,
                           'desatualizada', 'A proposta exibida não é a atual.')
        raise AcaoRecusada('A proposta mudou. Revise a nova proposta antes de decidir.', proposta_atualizada=True)

    # Confere com o Contech antes de decidir: o valor no Domínio pode ter mudado.
    try:
        atual = cliente.resultado(solicitacao.job_id)
    except cliente.ContechErro as erro:
        raise AcaoRecusada(mensagens.do_erro(erro), status_http=503, tecnico=mensagens.tecnico(erro))
    pendente = atual.get('pendingApproval')
    if not isinstance(pendente, dict) or pendente.get('id') != approval_id or pendente.get('proposalHash') != proposal_hash:
        with transaction.atomic():
            sol = SolicitacaoAutomacao.objects.select_for_update().get(pk=solicitacao.pk)
            if not _atualizar_proposta_de_resultado(sol, pendente):
                sol.status = str(atual.get('status') or sol.status)[:30]
            sol.save()
        _registrar_decisao(solicitacao, usuario, aprovar, approval_id, proposal_hash, alteracoes, motivo,
                           'desatualizada', 'A proposta foi substituída no serviço de automação.')
        sincronizar_solicitacao(solicitacao, forcar=True)
        raise AcaoRecusada('A proposta mudou. Revise a nova proposta antes de decidir.', proposta_atualizada=True)

    funcao = cliente.aprovar if aprovar else cliente.rejeitar
    try:
        resposta = funcao(solicitacao.job_id, approval_id, proposal_hash, identificacao(usuario), motivo or None)
    except cliente.ContechErro as erro:
        _registrar_decisao(solicitacao, usuario, aprovar, approval_id, proposal_hash, alteracoes, motivo,
                           'recusada', mensagens.do_erro(erro))
        sincronizar_solicitacao(solicitacao, forcar=True)
        raise AcaoRecusada(mensagens.do_erro(erro), status_http=409 if erro.http_status in (409, 422) else 502,
                           tecnico=mensagens.tecnico(erro))
    _registrar_decisao(solicitacao, usuario, aprovar, approval_id, proposal_hash, alteracoes, motivo, 'aceita',
                       str(resposta.get('approvalStatus') or '')[:500])
    sincronizar_solicitacao(solicitacao, forcar=True)
    return resposta


def _registrar_decisao(solicitacao, usuario, aprovar, approval_id, proposal_hash, alteracoes, motivo, resultado,
                       mensagem):
    DecisaoAprovacao.objects.create(
        solicitacao=solicitacao, usuario=usuario, decisao='aprovar' if aprovar else 'rejeitar',
        approval_id=str(approval_id or '')[:64], proposal_hash=str(proposal_hash or '')[:128],
        alteracoes=alteracoes if isinstance(alteracoes, list) else [], motivo=(motivo or '')[:2000],
        resultado=resultado, mensagem=(mensagem or '')[:500],
    )
    registrar(usuario, 'aprovar' if aprovar else 'rejeitar', empresa=solicitacao.empresa, solicitacao=solicitacao,
              resultado='sucesso' if resultado == 'aceita' else resultado,
              detalhes={'approvalId': approval_id, 'alteracoes': alteracoes})


def controlar(solicitacao, usuario, acao, motivo=''):
    """Pausar, retomar ou cancelar."""
    permitidos = {'pausar': estados.PAUSAVEIS, 'retomar': estados.RETOMAVEIS, 'cancelar': estados.CANCELAVEIS}
    if solicitacao.status == estados.ENVIANDO and acao == 'cancelar' and not solicitacao.job_id:
        solicitacao.status = estados.CANCELLED
        solicitacao.concluida_em = timezone.now()
        solicitacao.save()
        registrar(usuario, acao, empresa=solicitacao.empresa, solicitacao=solicitacao)
        return {'status': solicitacao.status}
    if solicitacao.status not in permitidos[acao] or not solicitacao.job_id:
        raise AcaoRecusada('A tarefa não permite esta ação no estado atual.')
    try:
        if acao == 'pausar':
            resposta = cliente.pausar(solicitacao.job_id)
        elif acao == 'retomar':
            resposta = cliente.retomar(solicitacao.job_id)
        else:
            resposta = cliente.cancelar(solicitacao.job_id, motivo, identificacao(usuario))
    except cliente.ContechErro as erro:
        registrar(usuario, acao, resultado='erro', empresa=solicitacao.empresa, solicitacao=solicitacao,
                  detalhes=mensagens.tecnico(erro))
        raise AcaoRecusada(mensagens.do_erro(erro), status_http=409 if erro.http_status in (409, 422) else 502,
                           tecnico=mensagens.tecnico(erro))
    registrar(usuario, acao, empresa=solicitacao.empresa, solicitacao=solicitacao, detalhes={'motivo': motivo})
    sincronizar_solicitacao(solicitacao, forcar=True)
    return resposta


def repetir(solicitacao, usuario):
    if solicitacao.status == estados.REQUIRES_REVIEW:
        raise AcaoRecusada('Confira no Domínio antes de solicitar de novo.')
    if not estados.pode_repetir(solicitacao.status, solicitacao.write_state):
        raise AcaoRecusada('Esta tarefa não pode ser repetida.')
    try:
        return criar_solicitacao(usuario, solicitacao.tipo, solicitacao.empresa_id, solicitacao.parametros,
                                 solicitacao.atividade_id, repete=solicitacao)
    except SolicitacaoRecusada as erro:
        raise AcaoRecusada(erro.mensagem, status_http=erro.status_http, tecnico=erro.tecnico)


# --- Notificações -----------------------------------------------------------------------

TEXTOS_NOTIFICACAO = {
    'inicio': 'começou a executar',
    'aguardando_conexao': 'aguarda a conexão com o Domínio',
    'aprovacao': 'aguarda aprovação da alteração proposta',
    'conclusao': 'foi concluída',
    'falha': 'falhou',
    'revisao': 'requer conferência manual no Domínio',
    'cancelamento': 'foi cancelada',
}


def notificar(solicitacao, tipo):
    """Usa o modelo Notificacao do Inovar. Cada tipo é enviado uma vez por tarefa
    (aprovação: uma vez por proposta)."""
    from empresas.models import Funcionario, Notificacao

    chave = f'aprovacao:{solicitacao.approval_id}' if tipo == 'aprovacao' else tipo
    with transaction.atomic():
        sol = SolicitacaoAutomacao.objects.select_for_update().get(pk=solicitacao.pk)
        enviadas = list(sol.notificacoes_enviadas or [])
        if chave in enviadas:
            return 0
        enviadas.append(chave)
        sol.notificacoes_enviadas = enviadas
        sol.save(update_fields=['notificacoes_enviadas'])

    if tipo == 'conclusao' and solicitacao.status == estados.PARTIAL_COMPLETION:
        texto = 'foi concluída parcialmente'
    else:
        texto = TEXTOS_NOTIFICACAO.get(tipo, tipo)
    alvo = solicitacao.empresa.nome if solicitacao.empresa_id else 'sem empresa'
    mensagem = f'[Automações] {solicitacao.titulo or solicitacao.tipo} ({alvo}) {texto}.'[:255]

    destinatarios = {solicitacao.solicitante_id}
    if solicitacao.atividade_id and solicitacao.atividade and solicitacao.atividade.responsavel_id:
        destinatarios.add(solicitacao.atividade.responsavel_id)
    if tipo == 'aprovacao':
        for usuario in Funcionario.objects.filter(is_active=True).exclude(cargo='cliente'):
            if tem_permissao(usuario, 'aprovar_alteracoes') and (
                    not solicitacao.empresa_id
                    or empresas_acessiveis(usuario).filter(pk=solicitacao.empresa_id).exists()):
                destinatarios.add(usuario.pk)
    Notificacao.objects.bulk_create([Notificacao(destinatario_id=d, mensagem=mensagem) for d in destinatarios if d])
    return len(destinatarios)
