"""API interna do módulo Automações (/api/automacoes/).

O frontend só fala com estas rotas; nunca com o Contech e nunca vê a chave de API.
Todo id recebido (tarefa, evidência, empresa) é conferido contra os registros locais
visíveis ao funcionário.
"""
import logging
import re
from datetime import datetime, time as dtime, timedelta

from django.core.cache import cache
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from empresas.models import Empresa

from . import cadastro_dominio, catalogo, estados, mensagens, servico
from .auditoria import registrar
from .contech import cliente
from .models import ConfiguracaoIntegracao, SolicitacaoAutomacao, VinculoDominio
from .permissoes import (
    eh_administrador, empresas_acessiveis, permissoes_do_usuario, requer, solicitacoes_visiveis, tem_permissao,
    ve_detalhes_tecnicos,
)

logger = logging.getLogger(__name__)

RE_CODIGO_DOMINIO = re.compile(r'^\d{1,10}$')
MIMES_EVIDENCIA = {'image/png', 'image/jpeg', 'image/webp', 'application/json', 'text/plain'}
TAMANHO_MAXIMO_EVIDENCIA = 20 * 1024 * 1024
RE_ID_EXTERNO = re.compile(r'^[A-Za-z0-9_-]{1,64}$')


class Paginacao(PageNumberPagination):
    page_size = 25
    page_size_query_param = 'page_size'
    max_page_size = 200


def _erro(mensagem, status_http, usuario=None, tecnico=None, **extra):
    corpo = {'erro': mensagem, **extra}
    if tecnico and usuario is not None and ve_detalhes_tecnicos(usuario):
        corpo['tecnico'] = tecnico
    return Response(corpo, status=status_http)


def _solicitacao_autorizada(request, solicitacao_id):
    return get_object_or_404(solicitacoes_visiveis(request.user), pk=solicitacao_id)


def _so_digitos(valor):
    return re.sub(r'\D', '', str(valor or ''))


def _nome_usuario(usuario):
    if not usuario:
        return ''
    return usuario.get_full_name() or usuario.username


# --- Serialização --------------------------------------------------------------------------


def _vinculo_dict(vinculo):
    if vinculo is None:
        return None
    return {
        'codigo_dominio': vinculo.codigo_dominio, 'cnpj': vinculo.cnpj, 'status': vinculo.status,
        'valido': vinculo.valido, 'ultima_validacao': vinculo.ultima_validacao,
        'atualizado_em': vinculo.atualizado_em,
    }


def _empresa_dict(empresa, vinculo=None):
    return {
        'id': empresa.id, 'nome': empresa.nome, 'razao_social': empresa.razao_social or empresa.nome,
        'cnpj': empresa.cnpj, 'carteira': empresa.carteira_clientes or '', 'vinculo': _vinculo_dict(vinculo),
    }


def _duracao(sol):
    inicio = sol.iniciada_em or sol.enviada_em
    if not inicio:
        return None
    fim = sol.concluida_em or (None if sol.status in estados.TERMINAIS else timezone.now())
    if not fim:
        return None
    return max(0, int((fim - inicio).total_seconds()))


def serializar(sol, usuario, detalhe=False):
    dados = {
        'id': sol.id,
        'tipo': sol.tipo,
        'titulo': sol.titulo or sol.tipo,
        'acesso': 'escrita' if sol.acesso == 'WRITE' else 'leitura',
        'exige_aprovacao': sol.modo_execucao == 'APPROVAL_REQUIRED',
        'experimental': sol.experimental,
        'empresa': {'id': sol.empresa_id, 'nome': sol.empresa.nome, 'cnpj': sol.empresa.cnpj} if sol.empresa_id else None,
        'codigo_dominio': sol.codigo_dominio,
        'carteira': sol.carteira,
        'solicitante': {'id': sol.solicitante_id, 'nome': _nome_usuario(sol.solicitante)},
        'atividade_id': sol.atividade_id,
        'status': sol.status,
        'status_rotulo': estados.rotulo(sol.status),
        'status_tom': estados.tom(sol.status),
        'ativa': sol.ativa,
        'aguardando_conexao': sol.status in estados.AGUARDANDO_CONEXAO,
        'progresso': sol.progresso if sol.progresso_variou else None,
        'mensagem': sol.mensagem,
        'write_state': sol.write_state,
        'write_state_rotulo': estados.ROTULOS_GRAVACAO.get(sol.write_state, ''),
        'resumo_resultado': sol.resumo_resultado,
        'divergencias': sol.divergencias,
        'erro_mensagem': sol.erro_mensagem,
        'aprovacao_pendente': sol.aprovacao_pendente,
        'solicitada_em': sol.solicitada_em,
        'iniciada_em': sol.iniciada_em,
        'concluida_em': sol.concluida_em,
        'atualizada_em': sol.atualizada_em,
        'duracao_segundos': _duracao(sol),
        'pode_repetir': estados.pode_repetir(sol.status, sol.write_state),
        'requer_conferencia': sol.status == estados.REQUIRES_REVIEW,
    }
    if ve_detalhes_tecnicos(usuario):
        dados['tecnico'] = {'job_id': sol.job_id, 'referencia': str(sol.referencia), 'erro_codigo': sol.erro_codigo,
                            'correlation_id': sol.correlation_id, 'ultima_sequencia': sol.ultima_sequencia}
    if detalhe or sol.aprovacao_pendente:
        dados['proposta'] = _proposta_dict(sol) if sol.approval_id else None
    if detalhe:
        dados['parametros'] = sol.parametros
        dados['resultado'] = sol.resultado
        dados['repete_id'] = sol.repete_id
        dados['decisoes'] = [{
            'id': d.id, 'usuario': _nome_usuario(d.usuario), 'decisao': d.decisao, 'resultado': d.resultado,
            'mensagem': d.mensagem, 'motivo': d.motivo, 'alteracoes': d.alteracoes, 'decidida_em': d.decidida_em,
            'approval_id': d.approval_id,
        } for d in sol.decisoes.select_related('usuario')]
        pode = lambda codigo: tem_permissao(usuario, codigo)  # noqa: E731
        dados['acoes'] = {
            'aprovar': sol.aprovacao_pendente and pode('aprovar_alteracoes'),
            'pausar': sol.status in estados.PAUSAVEIS and pode('controlar_execucao'),
            'retomar': sol.status in estados.RETOMAVEIS and pode('controlar_execucao'),
            'cancelar': (sol.status in estados.CANCELAVEIS or (sol.status == estados.ENVIANDO and not sol.job_id))
                        and pode('controlar_execucao'),
            'repetir': estados.pode_repetir(sol.status, sol.write_state) and pode(
                'solicitar_escrita' if sol.acesso == 'WRITE' else 'solicitar_leitura'),
            'ver_evidencias': pode('ver_evidencias'),
            'ver_custos': pode('ver_custos'),
        }
    return dados


def _proposta_dict(sol):
    proposta = sol.proposta or {}
    return {
        'approval_id': sol.approval_id,
        'proposal_hash': sol.proposal_hash,
        'pendente': sol.aprovacao_pendente,
        'resumo': sol.resumo_proposta,
        'empresa': proposta.get('company') or {},
        'vigencia': proposta.get('effectiveDate'),
        'periodo_exibido': proposta.get('periodDisplayed'),
        'alteracoes': [
            {'parametro': a.get('parameter'), 'rotulo': a.get('label') or a.get('parameter'), 'de': a.get('from'),
             'para': a.get('to')}
            for a in (proposta.get('changes') or []) if isinstance(a, dict)
        ],
        'evidencia_antes': (proposta.get('evidence') or {}).get('before'),
        'expira_em': sol.aprovacao_expira_em,
    }


# --- Permissões, situação e catálogo --------------------------------------------------------


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def minhas_permissoes(request):
    return Response({
        'permissoes': permissoes_do_usuario(request.user),
        'administrador': eh_administrador(request.user),
        'detalhes_tecnicos': ve_detalhes_tecnicos(request.user),
        'integracao': {
            'habilitada': cliente.habilitado(),
            'configurada': cliente.configurado(),
            'webhook_configurado': cliente.webhook_configurado(),
        },
    })


def _health():
    """GET /health com cache de 15 s. Não exige a chave de API."""
    if not cliente.habilitado():
        return {'disponivel': False, 'situacao': 'desativada', 'mensagem': mensagens.POR_TIPO['nao_configurado']}
    em_cache = cache.get('automacoes:health')
    if em_cache is not None:
        return em_cache
    try:
        dados = cliente.health()
        disponivel = dados.get('status') == 'ok'
        resultado = {'disponivel': disponivel, 'situacao': 'disponivel' if disponivel else 'degradada',
                     'mensagem': '' if disponivel else 'O serviço de automação está com problemas.'}
    except cliente.ContechErro as erro:
        resultado = {'disponivel': False, 'situacao': 'indisponivel', 'mensagem': mensagens.do_erro(erro)}
    cache.set('automacoes:health', resultado, 15)
    return resultado


@api_view(['GET'])
@permission_classes([IsAuthenticated, requer('visualizar_automacoes')])
def situacao(request):
    return Response({**_health(), 'configurada': cliente.configurado(),
                     'webhook_configurado': cliente.webhook_configurado()})


@api_view(['GET'])
@permission_classes([IsAuthenticated, requer('visualizar_automacoes')])
def catalogo_view(request):
    if not cliente.configurado():
        return _erro(mensagens.POR_TIPO['nao_configurado'], 503, codigo='nao_configurado')
    try:
        itens = catalogo.obter()
    except cliente.ContechErro as erro:
        return _erro(mensagens.do_erro(erro), 503, request.user, mensagens.tecnico(erro), codigo=erro.tipo)
    liberados = ConfiguracaoIntegracao.atual().tipos_experimentais_liberados or []
    return Response({'itens': [catalogo.avaliar(item, request.user, liberados) for item in itens]})


@api_view(['GET'])
@permission_classes([IsAuthenticated, requer('visualizar_automacoes')])
def modelos(request):
    if not cliente.configurado():
        return _erro(mensagens.POR_TIPO['nao_configurado'], 503, codigo='nao_configurado')
    try:
        itens = catalogo.obter_modelos()
    except cliente.ContechErro as erro:
        return _erro(mensagens.do_erro(erro), 503, request.user, mensagens.tecnico(erro), codigo=erro.tipo)
    return Response({'itens': [{
        'id': m.get('id'), 'nome': m.get('name'), 'versao': m.get('version'), 'ativo': bool(m.get('active')),
        'parametros': (m.get('content') or {}).get('parameters') if isinstance(m.get('content'), dict) else {},
        'conteudo': m.get('content') or {}, 'aprovado_por': m.get('approvedBy'), 'aprovado_em': m.get('approvedAt'),
    } for m in itens]})


# --- Empresas e vínculos com o Domínio ------------------------------------------------------


@api_view(['GET'])
@permission_classes([IsAuthenticated, requer('visualizar_automacoes')])
def empresas(request):
    qs = empresas_acessiveis(request.user).filter(ativo=True).order_by('nome')
    busca = (request.query_params.get('busca') or '').strip()
    if busca:
        digitos = _so_digitos(busca)
        filtro = Q(nome__icontains=busca) | Q(razao_social__icontains=busca)
        if digitos:
            filtro |= Q(cnpj__icontains=digitos) | Q(vinculo_dominio__codigo_dominio=digitos)
        qs = qs.filter(filtro)
    if request.query_params.get('somente_vinculadas') == '1':
        qs = qs.filter(vinculo_dominio__status=VinculoDominio.STATUS_ATIVO)
    vinculos = {v.empresa_id: v for v in VinculoDominio.objects.filter(empresa__in=qs)}
    limite = min(int(request.query_params.get('limite') or 50), 500)
    return Response({'itens': [_empresa_dict(e, vinculos.get(e.id)) for e in qs[:limite]], 'total': qs.count()})


@api_view(['GET', 'PUT', 'DELETE'])
@permission_classes([IsAuthenticated, requer('visualizar_automacoes')])
def vinculo(request, empresa_id):
    empresa = get_object_or_404(empresas_acessiveis(request.user), pk=empresa_id)
    atual = VinculoDominio.objects.filter(empresa=empresa).first()
    if request.method == 'GET':
        return Response(_empresa_dict(empresa, atual))
    if not tem_permissao(request.user, 'configurar_integracao'):
        return _erro('Você não possui permissão para configurar vínculos com o Domínio.', 403)
    if request.method == 'DELETE':
        if atual:
            antes = _vinculo_dict(atual)
            atual.status = VinculoDominio.STATUS_INATIVO
            atual.atualizado_por = request.user
            atual.save()
            registrar(request.user, 'desativar_vinculo', empresa=empresa, detalhes={'antes': str(antes)})
        return Response(_empresa_dict(empresa, atual))

    codigo = str(request.data.get('codigo_dominio') or '').strip()
    cnpj = _so_digitos(request.data.get('cnpj') or empresa.cnpj)
    erros = {}
    if not RE_CODIGO_DOMINIO.match(codigo or ''):
        erros['codigo_dominio'] = 'Informe o código da empresa no Domínio (somente números, até 10 dígitos).'
    if len(cnpj) != 14:
        erros['cnpj'] = 'O CNPJ deve ter 14 dígitos.'
    elif cnpj != _so_digitos(empresa.cnpj):
        erros['cnpj'] = 'O CNPJ não é o do cadastro desta empresa.'
    if erros:
        return Response({'erro': 'Dados do vínculo inválidos.', 'campos': erros}, status=400)
    status_vinculo = request.data.get('status') or VinculoDominio.STATUS_ATIVO
    if status_vinculo not in dict(VinculoDominio.STATUS_CHOICES):
        return Response({'erro': 'Situação do vínculo inválida.'}, status=400)
    if atual is None:
        atual = VinculoDominio(empresa=empresa)
    mudou_codigo = atual.codigo_dominio != codigo
    atual.codigo_dominio, atual.cnpj, atual.status, atual.atualizado_por = codigo, cnpj, status_vinculo, request.user
    if mudou_codigo:
        atual.ultima_validacao = None
        atual.validado_por_solicitacao = None
    atual.save()
    registrar(request.user, 'configurar_vinculo', empresa=empresa,
              detalhes={'codigo_dominio': codigo, 'status': status_vinculo})
    return Response(_empresa_dict(empresa, atual))


@api_view(['GET'])
@permission_classes([IsAuthenticated, requer('visualizar_automacoes')])
def cadastro_dominio_previa(request, empresa_id):
    """Dados que o pedido de cadastro no Domínio vai enviar (montados do cadastro do Inovar)."""
    empresa = get_object_or_404(empresas_acessiveis(request.user), pk=empresa_id)
    parametros, faltando, avisos = cadastro_dominio.montar_parametros(empresa)
    atual = VinculoDominio.objects.filter(empresa=empresa).first()
    return Response({'empresa': _empresa_dict(empresa, atual), 'parametros': parametros,
                     'faltando': faltando, 'avisos': avisos})


# --- Solicitações ------------------------------------------------------------------------


def _filtrar(request, qs):
    p = request.query_params
    if p.get('empresa'):
        qs = qs.filter(empresa_id=p['empresa'])
    if p.get('solicitante'):
        qs = qs.filter(solicitante_id=p['solicitante'])
    if p.get('tipo'):
        qs = qs.filter(tipo=p['tipo'])
    if p.get('carteira'):
        qs = qs.filter(carteira=p['carteira'])
    if p.get('atividade'):
        qs = qs.filter(atividade_id=p['atividade'])
    grupo = p.get('grupo')
    if grupo == 'ativas':
        qs = qs.filter(status__in=estados.ATIVOS)
    elif grupo == 'aprovacao':
        qs = qs.filter(status=estados.WAITING_APPROVAL)
    elif grupo == 'finalizadas':
        qs = qs.filter(status__in=estados.TERMINAIS)
    if p.get('status'):
        qs = qs.filter(status__in=p['status'].split(','))
    inicio, fim = parse_date(p.get('inicio') or ''), parse_date(p.get('fim') or '')
    if inicio:
        qs = qs.filter(solicitada_em__gte=timezone.make_aware(datetime.combine(inicio, dtime.min)))
    if fim:
        qs = qs.filter(solicitada_em__lt=timezone.make_aware(datetime.combine(fim + timedelta(days=1), dtime.min)))
    return qs


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, requer('visualizar_automacoes')])
def solicitacoes(request):
    if request.method == 'POST':
        return _criar(request)
    qs = _filtrar(request, solicitacoes_visiveis(request.user))
    if request.query_params.get('grupo') in ('ativas', 'aprovacao'):
        # Polling da tela: atualiza pelo feed de eventos (no máximo a cada 5 s).
        servico.sincronizar_feed()
        qs = _filtrar(request, solicitacoes_visiveis(request.user))
    paginador = Paginacao()
    pagina = paginador.paginate_queryset(qs, request)
    return paginador.get_paginated_response([serializar(s, request.user) for s in pagina])


def _criar(request):
    dados = request.data if isinstance(request.data, dict) else {}
    tipo = str(dados.get('tipo') or '')[:64]
    if not tipo:
        return _erro('Escolha a automação.', 400)
    try:
        solicitacao = servico.criar_solicitacao(
            request.user, tipo, dados.get('empresa_id') or None, dados.get('parametros') or {},
            dados.get('atividade_id') or None,
        )
    except servico.SolicitacaoRecusada as erro:
        return _erro(erro.mensagem, erro.status_http, request.user, erro.tecnico, erros=erro.erros)
    corpo = serializar(solicitacao, request.user, detalhe=True)
    if solicitacao.status == estados.ENVIANDO:
        corpo['aviso'] = ('O serviço de automação não respondeu. O pedido foi registrado e será reenviado '
                          'automaticamente, sem duplicar.')
    elif solicitacao.status == estados.ERRO_ENVIO:
        return _erro(solicitacao.erro_mensagem or 'O serviço de automação recusou o pedido.', 422, request.user,
                     {'codigo': solicitacao.erro_codigo, 'correlation_id': solicitacao.correlation_id},
                     solicitacao=corpo)
    return Response(corpo, status=201)


@api_view(['GET'])
@permission_classes([IsAuthenticated, requer('visualizar_automacoes')])
def solicitacao_detalhe(request, solicitacao_id):
    sol = _solicitacao_autorizada(request, solicitacao_id)
    if sol.ativa or (sol.status in estados.TERMINAIS and not sol.resultado_obtido):
        servico.sincronizar_solicitacao(sol)
        sol.refresh_from_db()
    corpo = serializar(sol, request.user, detalhe=True)
    corpo['passos'], corpo['eventos'], corpo['evidencias'] = [], [], []
    corpo['contech_disponivel'] = True
    if sol.job_id and cliente.configurado():
        try:
            corpo['passos'] = [{'seq': p.get('seq'), 'nome': p.get('name'), 'tipo': p.get('kind'),
                                'status': p.get('status'), 'criado_em': p.get('createdAt')}
                               for p in cliente.passos(sol.job_id)]
            corpo['eventos'] = [{'seq': e.get('seq'), 'tipo': e.get('type'), 'status': e.get('status'),
                                 'status_rotulo': estados.rotulo(e.get('status')),
                                 'mensagem': _mensagem_evento(e), 'criado_em': e.get('createdAt')}
                                for e in cliente.eventos_job(sol.job_id, 0)]
            if tem_permissao(request.user, 'ver_evidencias'):
                corpo['evidencias'] = [{'id': ev.get('id'), 'rotulo': ev.get('label'), 'tipo': ev.get('kind'),
                                        'mime': ev.get('mime'), 'tamanho': ev.get('sizeBytes'),
                                        'criado_em': ev.get('createdAt'), 'expira_em': ev.get('expiresAt')}
                                       for ev in cliente.evidencias(sol.job_id)]
            if tem_permissao(request.user, 'ver_custos'):
                corpo['custo'] = _custo(cliente.uso_job(sol.job_id))
        except cliente.ContechErro as erro:
            corpo['contech_disponivel'] = False
            corpo['aviso'] = mensagens.do_erro(erro)
            if ve_detalhes_tecnicos(request.user):
                corpo['tecnico_consulta'] = mensagens.tecnico(erro)
    return Response(corpo)


def _mensagem_evento(evento):
    if evento.get('status') in estados.AGUARDANDO_CONEXAO:
        return ''
    dados = evento.get('data') if isinstance(evento.get('data'), dict) else {}
    texto = dados.get('message') or dados.get('summary') or ''
    return str(texto)[:300]


def _custo(uso):
    return {'estimado_usd': uso.get('estimatedCostUsd'), 'chamadas': uso.get('calls'),
            'aviso': 'Valor estimado em dólares (USD), calculado pelo serviço de automação.'}


def _acao(request, solicitacao_id, permissao, executar):
    sol = _solicitacao_autorizada(request, solicitacao_id)
    if not tem_permissao(request.user, permissao):
        return _erro('Você não possui permissão para esta operação.', 403)
    try:
        executar(sol)
    except servico.AcaoRecusada as erro:
        sol.refresh_from_db()
        return _erro(erro.mensagem, erro.status_http, request.user, erro.tecnico,
                     proposta_atualizada=erro.proposta_atualizada,
                     solicitacao=serializar(sol, request.user, detalhe=True))
    sol.refresh_from_db()
    return Response(serializar(sol, request.user, detalhe=True))


def _decisao(request, solicitacao_id, aprovar):
    dados = request.data if isinstance(request.data, dict) else {}
    approval_id = str(dados.get('approval_id') or '')
    proposal_hash = str(dados.get('proposal_hash') or '')
    motivo = str(dados.get('motivo') or '')[:2000]
    if not approval_id or not proposal_hash:
        return _erro('Proposta não informada.', 400)
    return _acao(request, solicitacao_id, 'aprovar_alteracoes',
                 lambda sol: servico.decidir(sol, request.user, aprovar, approval_id, proposal_hash, motivo))


@api_view(['POST'])
@permission_classes([IsAuthenticated, requer('visualizar_automacoes')])
def aprovar(request, solicitacao_id):
    return _decisao(request, solicitacao_id, True)


@api_view(['POST'])
@permission_classes([IsAuthenticated, requer('visualizar_automacoes')])
def rejeitar(request, solicitacao_id):
    return _decisao(request, solicitacao_id, False)


@api_view(['POST'])
@permission_classes([IsAuthenticated, requer('visualizar_automacoes')])
def controlar(request, solicitacao_id, acao):
    if acao not in ('pausar', 'retomar', 'cancelar'):
        return _erro('Ação desconhecida.', 404)
    motivo = str((request.data or {}).get('motivo') or '')[:2000] if isinstance(request.data, dict) else ''
    return _acao(request, solicitacao_id, 'controlar_execucao',
                 lambda sol: servico.controlar(sol, request.user, acao, motivo))


@api_view(['POST'])
@permission_classes([IsAuthenticated, requer('visualizar_automacoes')])
def repetir(request, solicitacao_id):
    sol = _solicitacao_autorizada(request, solicitacao_id)
    try:
        nova = servico.repetir(sol, request.user)
    except servico.AcaoRecusada as erro:
        return _erro(erro.mensagem, erro.status_http, request.user, erro.tecnico)
    return Response(serializar(nova, request.user, detalhe=True), status=201)


@api_view(['GET'])
@permission_classes([IsAuthenticated, requer('ver_evidencias')])
def evidencia(request, solicitacao_id, evidencia_id):
    """Proxy da evidência: confere acesso local e que a evidência é da tarefa. Não copia o arquivo."""
    sol = _solicitacao_autorizada(request, solicitacao_id)
    if not sol.job_id or not RE_ID_EXTERNO.match(evidencia_id):
        return _erro('Evidência não encontrada.', 404)
    try:
        if evidencia_id not in {str(ev.get('id')) for ev in cliente.evidencias(sol.job_id)}:
            return _erro('Evidência não encontrada.', 404)
        conteudo, mime = cliente.arquivo_evidencia(sol.job_id, evidencia_id)
    except cliente.ContechNaoEncontrado:
        return _erro('Evidência não encontrada ou expirada.', 404)
    except cliente.ContechErro as erro:
        return _erro(mensagens.do_erro(erro), 503, request.user, mensagens.tecnico(erro))
    mime = (mime or '').split(';')[0].strip().lower()
    if mime not in MIMES_EVIDENCIA or len(conteudo) > TAMANHO_MAXIMO_EVIDENCIA:
        return _erro('Formato de evidência não suportado.', 415)
    registrar(request.user, 'ver_evidencia', empresa=sol.empresa, solicitacao=sol, detalhes={'evidencia': evidencia_id})
    resposta = HttpResponse(conteudo, content_type=mime)
    resposta['Content-Disposition'] = 'inline'
    resposta['X-Content-Type-Options'] = 'nosniff'
    resposta['Cache-Control'] = 'private, no-store'
    return resposta


# --- Painel e custos -----------------------------------------------------------------------


@api_view(['GET'])
@permission_classes([IsAuthenticated, requer('visualizar_automacoes')])
def painel(request):
    qs = _filtrar(request, solicitacoes_visiveis(request.user))
    total = qs.count()
    concluidas = qs.filter(status=estados.COMPLETED).count()
    com_falha = qs.filter(status__in=[estados.FAILED, estados.ERRO_ENVIO]).count()
    finalizadas = qs.filter(status__in=estados.TERMINAIS - {estados.CANCELLED}).count()
    duracoes = [
        (fim - inicio).total_seconds()
        for inicio, fim in qs.filter(status=estados.COMPLETED, iniciada_em__isnull=False, concluida_em__isnull=False)
        .values_list('iniciada_em', 'concluida_em')[:1000]
    ]
    return Response({
        'indicadores': {
            'total': total,
            'em_execucao': qs.filter(status__in=estados.EM_EXECUCAO).count(),
            'aguardando_conexao': qs.filter(status__in=estados.AGUARDANDO_CONEXAO).count(),
            'aguardando_aprovacao': qs.filter(status=estados.WAITING_APPROVAL).count(),
            'concluidas': concluidas,
            'com_falha': com_falha,
            'requer_conferencia': qs.filter(status=estados.REQUIRES_REVIEW).count(),
            'canceladas': qs.filter(status=estados.CANCELLED).count(),
            'taxa_sucesso': round(100 * concluidas / finalizadas, 1) if finalizadas else None,
            'tempo_medio_segundos': int(sum(duracoes) / len(duracoes)) if duracoes else None,
            'amostra_tempo_medio': len(duracoes),
        },
        # Economia de tempo não é exibida: não há medição real do tempo manual equivalente.
        'economia_tempo': None,
        'ultimas': [serializar(s, request.user) for s in qs[:10]],
        'servico': _health(),
        'filtros': {
            'tipos': sorted(set(solicitacoes_visiveis(request.user).values_list('tipo', flat=True))),
            'solicitantes': [
                {'id': u_id, 'nome': (f'{nome} {sobrenome}'.strip() or login)}
                for u_id, nome, sobrenome, login in solicitacoes_visiveis(request.user)
                .values_list('solicitante_id', 'solicitante__first_name', 'solicitante__last_name',
                             'solicitante__username').distinct()
            ],
        },
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated, requer('ver_custos')])
def custos(request):
    if not cliente.configurado():
        return _erro(mensagens.POR_TIPO['nao_configurado'], 503)
    inicio, fim = parse_date(request.query_params.get('inicio') or ''), parse_date(request.query_params.get('fim') or '')
    desde = timezone.make_aware(datetime.combine(inicio, dtime.min)) if inicio else None
    ate = timezone.make_aware(datetime.combine(fim + timedelta(days=1), dtime.min)) if fim else None
    try:
        uso = cliente.uso(desde, ate)
    except cliente.ContechErro as erro:
        return _erro(mensagens.do_erro(erro), 503, request.user, mensagens.tecnico(erro))
    return Response({**_custo(uso), 'abrangencia': 'Consumo de todo o Inovar no serviço de automação.'})


# --- Configuração da integração ------------------------------------------------------------


@api_view(['GET', 'PUT'])
@permission_classes([IsAuthenticated, requer('configurar_integracao')])
def configuracao(request):
    config = ConfiguracaoIntegracao.atual()
    if request.method == 'PUT':
        if not eh_administrador(request.user):
            return _erro('Somente administradores liberam automações experimentais.', 403)
        tipos = request.data.get('tipos_experimentais_liberados') if isinstance(request.data, dict) else None
        if not isinstance(tipos, list) or not all(isinstance(t, str) and re.match(r'^[A-Z0-9_]{1,64}$', t) for t in tipos):
            return _erro('Lista de automações inválida.', 400)
        antes = list(config.tipos_experimentais_liberados or [])
        config.tipos_experimentais_liberados = sorted(set(tipos))
        config.atualizado_por = request.user
        config.save()
        registrar(request.user, 'liberar_experimentais', detalhes={'antes': antes,
                                                                    'depois': config.tipos_experimentais_liberados})
    capacidades = None
    if cliente.configurado():
        try:
            dados = cliente.capacidades()
            capacidades = {'escopos': dados.get('yourScopes') or [], 'eventos': dados.get('webhookEvents') or [],
                           'modelo_sessao': dados.get('sessionModel'),
                           'automacoes_habilitadas': dados.get('enabledAutomations') or []}
        except cliente.ContechErro as erro:
            capacidades = {'erro': mensagens.do_erro(erro)}
    return Response({
        'tipos_experimentais_liberados': config.tipos_experimentais_liberados or [],
        'atualizado_em': config.atualizado_em,
        'atualizado_por': _nome_usuario(config.atualizado_por),
        'integracao': {
            'habilitada': cliente.habilitado(), 'configurada': cliente.configurado(),
            'webhook_configurado': cliente.webhook_configurado(),
            'endereco_webhook': '/api/webhook/contech-agent/',
            'ultimo_evento_recebido': config.cursor_eventos,
        },
        'servico': _health(),
        'capacidades': capacidades,
        'vinculos': VinculoDominio.objects.filter(empresa__in=empresas_acessiveis(request.user)).count(),
        'empresas': Empresa.objects.filter(pk__in=empresas_acessiveis(request.user)).count(),
    })
