"""API da integração com a Domínio (envio de XMLs à Escrita Fiscal)."""
from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_date
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import integracao_dominio as servico
from .auditoria_log import registrar
from .clientes import dominio as api
from .models import DocumentoFiscal, EnvioDominio, IntegracaoDominio
from .permissoes import empresas_acessiveis, requer
from .views import Paginacao, _empresa_autorizada

TIPOS_ENVIO = [{'valor': valor, 'texto': texto} for valor, texto in DocumentoFiscal.CLASSIFICACAO_CHOICES
               if valor in servico.CLASSIFICACOES_VALIDAS]


class IntegracaoSerializer(serializers.ModelSerializer):
    empresa_nome = serializers.CharField(source='empresa.nome', read_only=True)
    empresa_cnpj = serializers.CharField(source='empresa.cnpj', read_only=True)
    situacao_display = serializers.CharField(source='get_situacao_display', read_only=True)
    classificacoes = serializers.ListField(source='classificacoes_efetivas', read_only=True)
    totais = serializers.SerializerMethodField()

    class Meta:
        model = IntegracaoDominio
        fields = ['id', 'empresa', 'empresa_nome', 'empresa_cnpj', 'chave_final', 'ativo', 'envio_automatico',
                  'classificacoes', 'data_inicial', 'situacao', 'situacao_display', 'ultimo_erro', 'validada_em',
                  'atualizado_em', 'totais']

    def get_totais(self, obj):
        return self.context.get('totais', {}).get(obj.empresa_id, {})


class EnvioSerializer(serializers.ModelSerializer):
    empresa_nome = serializers.CharField(source='empresa.nome', read_only=True)
    situacao_display = serializers.CharField(source='get_situacao_display', read_only=True)
    documento_tipo = serializers.CharField(source='documento.get_tipo_documento_display', read_only=True)
    documento_numero = serializers.CharField(source='documento.numero', read_only=True)
    documento_chave = serializers.CharField(source='documento.chave', read_only=True)
    documento_emitente = serializers.CharField(source='documento.emitente_nome', read_only=True)
    documento_emissao = serializers.DateTimeField(source='documento.data_emissao', read_only=True)
    documento_valor = serializers.DecimalField(source='documento.valor_total', max_digits=16, decimal_places=2,
                                               read_only=True)

    class Meta:
        model = EnvioDominio
        fields = ['id', 'documento', 'empresa', 'empresa_nome', 'situacao', 'situacao_display', 'origem',
                  'identificador_lote', 'tentativas', 'proxima_tentativa', 'mensagem', 'enviado_em', 'confirmado_em',
                  'atualizado_em', 'documento_tipo', 'documento_numero', 'documento_chave', 'documento_emitente',
                  'documento_emissao', 'documento_valor']


def _totais_por_empresa(empresa_ids):
    from django.db.models import Count
    totais = {}
    for linha in (EnvioDominio.objects.filter(empresa_id__in=empresa_ids)
                  .values('empresa_id', 'situacao').annotate(qtd=Count('id'))):
        totais.setdefault(linha['empresa_id'], {})[linha['situacao']] = linha['qtd']
    return totais


@api_view(['GET'])
@permission_classes([IsAuthenticated, requer('view_documentofiscal')])
def painel(request):
    """Situação geral: credenciais do parceiro, empresas com chave e totais da fila."""
    integracoes = (IntegracaoDominio.objects.filter(empresa__in=empresas_acessiveis(request.user))
                   .select_related('empresa').order_by('empresa__nome'))
    totais = _totais_por_empresa([i.empresa_id for i in integracoes])
    geral = {}
    for por_situacao in totais.values():
        for situacao, qtd in por_situacao.items():
            geral[situacao] = geral.get(situacao, 0) + qtd
    return Response({
        'credenciais_configuradas': api.credenciais_configuradas(),
        'tipos_envio': TIPOS_ENVIO,
        'classificacoes_padrao': IntegracaoDominio.CLASSIFICACOES_PADRAO,
        'totais': geral,
        'empresas': IntegracaoSerializer(integracoes, many=True, context={'totais': totais}).data,
    })


@api_view(['GET', 'PUT', 'DELETE'])
@permission_classes([IsAuthenticated, requer('configurar_integracoes')])
def configuracao(request, empresa_id):
    empresa = _empresa_autorizada(request, empresa_id)
    integracao = IntegracaoDominio.objects.filter(empresa=empresa).first()
    if request.method == 'GET':
        if integracao is None:
            return Response({'empresa': empresa.pk, 'empresa_nome': empresa.nome, 'configurada': False})
        return Response({**IntegracaoSerializer(integracao).data, 'configurada': True})
    if request.method == 'DELETE':
        if integracao is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        if EnvioDominio.objects.filter(empresa=empresa, situacao__in=['pendente', 'enviado']).exists():
            return Response({'erro': 'Há envios na fila ou aguardando confirmação. Desative a integração em vez de '
                                     'removê-la.'}, status=status.HTTP_400_BAD_REQUEST)
        registrar(request.user, empresa, 'dominio_remover_chave')
        integracao.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    dados = dict(request.data)
    if 'data_inicial' in dados and dados['data_inicial']:
        data = parse_date(str(dados['data_inicial']))
        if data is None:
            return Response({'erro': 'Data inicial inválida.'}, status=status.HTTP_400_BAD_REQUEST)
        dados['data_inicial'] = data
    try:
        integracao = servico.salvar_configuracao(empresa, dados, request.user)
    except servico.ConfiguracaoInvalidaError as exc:
        return Response({'erro': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    resposta = {**IntegracaoSerializer(integracao).data, 'configurada': True}
    if dados.get('chave') and api.credenciais_configuradas():
        try:
            ok, mensagem = servico.validar_chave(integracao, request.user)
        except api.DominioError as exc:
            ok, mensagem = False, str(exc)
        integracao.refresh_from_db()
        resposta = {**IntegracaoSerializer(integracao).data, 'configurada': True, 'validacao': {'ok': ok,
                                                                                              'mensagem': mensagem}}
    return Response(resposta)


@api_view(['POST'])
@permission_classes([IsAuthenticated, requer('configurar_integracoes')])
def validar(request, empresa_id):
    empresa = _empresa_autorizada(request, empresa_id)
    integracao = get_object_or_404(IntegracaoDominio, empresa=empresa)
    try:
        ok, mensagem = servico.validar_chave(integracao, request.user)
    except api.DominioNaoConfiguradoError as exc:
        return Response({'erro': str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    except api.DominioComunicacaoError as exc:
        return Response({'erro': str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
    integracao.refresh_from_db()
    return Response({'ok': ok, 'mensagem': mensagem, 'integracao': IntegracaoSerializer(integracao).data},
                    status=status.HTTP_200_OK if ok else status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([IsAuthenticated, requer('solicitar_sincronizacao')])
def enviar(request):
    """Coloca documentos na fila: {documentos: [ids]} e, opcionalmente, reenviar=true."""
    ids = request.data.get('documentos') or []
    if not isinstance(ids, list) or not ids or len(ids) > 500:
        return Response({'erro': 'Selecione de 1 a 500 documentos.'}, status=status.HTTP_400_BAD_REQUEST)
    documentos = list(DocumentoFiscal.objects.filter(pk__in=ids, empresa__in=empresas_acessiveis(request.user))
                      .select_related('empresa'))
    resultado = servico.enfileirar(documentos, request.user, reenviar=bool(request.data.get('reenviar')))
    resultado['credenciais_configuradas'] = api.credenciais_configuradas()
    return Response(resultado)


@api_view(['GET'])
@permission_classes([IsAuthenticated, requer('view_documentofiscal')])
def envios(request):
    qs = (EnvioDominio.objects.filter(empresa__in=empresas_acessiveis(request.user))
          .select_related('empresa', 'documento'))
    if request.query_params.get('situacao'):
        qs = qs.filter(situacao__in=request.query_params['situacao'].split(','))
    if request.query_params.get('empresa'):
        qs = qs.filter(empresa_id=request.query_params['empresa'])
    busca = (request.query_params.get('busca') or '').strip()
    if busca:
        from django.db.models import Q
        qs = qs.filter(Q(documento__numero=busca) | Q(documento__chave__icontains=busca)
                       | Q(documento__emitente_nome__icontains=busca))
    paginador = Paginacao()
    pagina = paginador.paginate_queryset(qs, request)
    return paginador.get_paginated_response(EnvioSerializer(pagina, many=True).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated, requer('solicitar_sincronizacao')])
def reenviar(request, envio_id):
    envio = get_object_or_404(EnvioDominio.objects.select_related('documento__empresa'), pk=envio_id,
                              empresa__in=empresas_acessiveis(request.user))
    resultado = servico.enfileirar([envio.documento], request.user, reenviar=True)
    if not resultado['enfileirados']:
        return Response({'erro': resultado['ignorados'][0]['motivo']}, status=status.HTTP_400_BAD_REQUEST)
    return Response(resultado)


@api_view(['GET'])
@permission_classes([IsAuthenticated, requer('view_documentofiscal')])
def conciliacao(request):
    competencia = None
    if request.query_params.get('competencia'):
        competencia = parse_date(f"{request.query_params['competencia']}-01")
        if competencia is None:
            return Response({'erro': 'Competência inválida (use AAAA-MM).'}, status=status.HTTP_400_BAD_REQUEST)
    empresas = empresas_acessiveis(request.user)
    if request.query_params.get('empresa'):
        empresas = empresas.filter(pk=request.query_params['empresa'])
    return Response({'competencia': request.query_params.get('competencia', ''),
                     'linhas': servico.conciliacao(empresas, competencia)})
