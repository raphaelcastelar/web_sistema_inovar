from rest_framework import serializers
from .models import Empresa, EmpresaAvulsaFaturamento, Tag, Socio, DocumentosConstitutivos, XML, DepartamentoPessoal, SimplesNacional, Outros, DocumentoEmpresa, TipoDocumento, HistoricoEnvios, HistoricoStatusEmpresa, Funcionario, Pendencia, Notificacao, UltimoResultadoSessao, BoletoBB, PaginaSistema, Atividade, BlocoExecucao
from .folder_structure import FOLDER_DEFINITIONS
from .utils import format_cnpj, is_valid_cnpj, normalizar_nome_empresa
from .page_catalog import NAVBAR_SECTIONS
from .company_storage import rename_company_folder
from .document_storage import rename_document_file
from .document_catalog import is_free_document_type
from django.db import transaction
from django.utils import timezone
import re
import os
import logging

logger = logging.getLogger(__name__)


def archived_document_name(document, replaced_on=None):
    """Monta o nome preservado de uma versao que deixou de ser a atual."""
    original_name = document.nome_arquivo
    stem, extension = os.path.splitext(original_name)
    if document.tipo_documento.codigo == 'ultima_alteracao':
        replaced_on = replaced_on or timezone.localdate()
        suffix = f'_SUBSTITUIDO_EM_{replaced_on:%d_%m_%Y}_V{document.versao}_{document.pk}'
    else:
        suffix = f'_V{document.versao}_{document.pk}'

    max_length = DocumentoEmpresa._meta.get_field('nome_arquivo').max_length
    available_stem_length = max(1, max_length - len(extension) - len(suffix))
    return f'{stem[:available_stem_length]}{suffix}{extension}'


class AtividadeSerializer(serializers.ModelSerializer):
    empresaId = serializers.PrimaryKeyRelatedField(source='empresa', queryset=Empresa.objects.all(), allow_null=True, required=False)
    responsavelId = serializers.PrimaryKeyRelatedField(source='responsavel', queryset=Funcionario.objects.filter(is_active=True), allow_null=True, required=False)
    compartilhadoCom = serializers.PrimaryKeyRelatedField(source='compartilhados', queryset=Funcionario.objects.filter(is_active=True), many=True, required=False)
    dataPlanejada = serializers.DateField(source='data_planejada', allow_null=True, required=False)
    duracaoEstimada = serializers.IntegerField(source='duracao_estimada', allow_null=True, required=False, min_value=1)
    recorrenciaOrigemId = serializers.PrimaryKeyRelatedField(source='recorrencia_origem', read_only=True)
    criadaEm = serializers.DateTimeField(source='criada_em', read_only=True)
    atualizadaEm = serializers.DateTimeField(source='atualizada_em', read_only=True)
    concluidaEm = serializers.DateTimeField(source='concluida_em', read_only=True)
    concluidaPorId = serializers.PrimaryKeyRelatedField(source='concluida_por', read_only=True)
    autorId = serializers.PrimaryKeyRelatedField(source='autor', read_only=True)
    empresaNome = serializers.CharField(source='empresa.nome', read_only=True)
    responsavelNome = serializers.SerializerMethodField()
    autorNome = serializers.SerializerMethodField()
    responsavelAutomaticoId = serializers.PrimaryKeyRelatedField(source='responsavel_automatico', read_only=True)
    chaveOcorrencia = serializers.CharField(source='chave_ocorrencia', read_only=True)

    class Meta:
        model = Atividade
        fields = [
            'id', 'titulo', 'descricao', 'tipo', 'origem', 'empresaId', 'empresaNome',
            'responsavelId', 'responsavelNome', 'compartilhadoCom', 'dataPlanejada',
            'prazo', 'inicio', 'termino', 'duracaoEstimada', 'prioridade', 'estado',
            'privada', 'frequencia', 'recorrenciaOrigemId', 'autorId', 'autorNome',
            'obrigacao', 'competencia', 'departamento', 'chaveOcorrencia',
            'responsavelAutomaticoId',
            'concluidaEm', 'concluidaPorId', 'criadaEm', 'atualizadaEm',
        ]
        read_only_fields = [
            'origem', 'obrigacao', 'competencia', 'departamento',
            'chaveOcorrencia', 'responsavelAutomaticoId',
        ]

    def get_responsavelNome(self, obj):
        return (obj.responsavel.get_full_name() or obj.responsavel.username) if obj.responsavel else ''

    def get_autorNome(self, obj):
        return (obj.autor.get_full_name() or obj.autor.username) if obj.autor else ''

    def validate(self, attrs):
        atual = getattr(self, 'instance', None)
        if atual and atual.origem == 'automatica':
            campos_permitidos = {
                'responsavel', 'data_planejada', 'duracao_estimada', 'prioridade', 'estado'
            }
            campos_bloqueados = set(attrs) - campos_permitidos
            if campos_bloqueados:
                raise serializers.ValidationError(
                    'Tarefas automáticas permitem alterar somente responsável, data planejada, '
                    'duração, prioridade e estado.'
                )
        tipo = attrs.get('tipo', getattr(atual, 'tipo', 'tarefa'))
        data = attrs.get('data_planejada', getattr(atual, 'data_planejada', None))
        prazo = attrs.get('prazo', getattr(atual, 'prazo', None))
        inicio = attrs.get('inicio', getattr(atual, 'inicio', None))
        termino = attrs.get('termino', getattr(atual, 'termino', None))
        frequencia = attrs.get('frequencia', getattr(atual, 'frequencia', 'nenhuma'))
        if tipo == 'tarefa' and not data:
            raise serializers.ValidationError({'dataPlanejada': 'Informe a data planejada.'})
        if tipo == 'compromisso' and (not inicio or not termino or termino <= inicio):
            raise serializers.ValidationError({'termino': 'O término deve ser posterior ao início.'})
        if (not atual or atual.origem != 'automatica') and prazo and data and prazo < data:
            raise serializers.ValidationError({'prazo': 'O prazo deve ser igual ou posterior à data planejada.'})
        if tipo != 'tarefa' and frequencia != 'nenhuma':
            raise serializers.ValidationError({'frequencia': 'Somente tarefas podem ser recorrentes.'})
        return attrs


class BlocoExecucaoSerializer(serializers.ModelSerializer):
    atividadeId = serializers.PrimaryKeyRelatedField(source='atividade', queryset=Atividade.objects.all())
    responsavelId = serializers.PrimaryKeyRelatedField(source='responsavel', queryset=Funcionario.objects.filter(is_active=True))

    class Meta:
        model = BlocoExecucao
        fields = ['id', 'atividadeId', 'responsavelId', 'inicio', 'termino', 'criado_em', 'atualizado_em']
        read_only_fields = ['criado_em', 'atualizado_em']

    def validate(self, attrs):
        inicio = attrs.get('inicio', getattr(self.instance, 'inicio', None))
        termino = attrs.get('termino', getattr(self.instance, 'termino', None))
        if not inicio or not termino or termino <= inicio:
            raise serializers.ValidationError({'termino': 'O término deve ser posterior ao início.'})
        return attrs


def visible_tags_for_request(request):
    queryset = Tag.objects.all()
    user = getattr(request, 'user', None)
    cargo = getattr(user, 'cargo', None)
    if cargo == 'admin':
        return queryset
    if not cargo:
        return queryset.none()
    return queryset.filter(cargo=cargo)


def unique_tags_by_name(tags):
    unique_tags = {}
    for tag in tags:
        key = str(tag.nome or '').strip().casefold()
        if key and key not in unique_tags:
            unique_tags[key] = tag
    return list(unique_tags.values())


def _get_request_visible_tag_ids(request):
    if request is None:
        return None

    cache_attr = '_visible_tag_ids_cache'
    if not hasattr(request, cache_attr):
        setattr(request, cache_attr, set(visible_tags_for_request(request).values_list('id', flat=True)))
    return getattr(request, cache_attr)


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'nome', 'cor', 'cargo', 'criado_em']
        read_only_fields = ['id', 'cargo', 'criado_em']

    def validate_nome(self, value):
        nome = str(value or '').strip()
        if not nome:
            raise serializers.ValidationError("O nome da tag é obrigatório.")
        return nome

    def validate_cor(self, value):
        cor = str(value or '').strip()
        if not re.fullmatch(r'^#[0-9A-Fa-f]{6}$', cor):
            raise serializers.ValidationError("A cor da tag deve estar no formato hexadecimal. Ex: #10B981")
        return cor

    def validate(self, attrs):
        request = self.context.get('request')
        cargo = getattr(getattr(request, 'user', None), 'cargo', None)
        nome = attrs.get('nome', getattr(self.instance, 'nome', None))

        if nome and cargo:
            queryset = Tag.objects.filter(nome=nome)
            if cargo != 'admin':
                queryset = queryset.filter(cargo=cargo)
            if self.instance:
                queryset = queryset.exclude(pk=self.instance.pk)
            if queryset.exists():
                raise serializers.ValidationError({'nome': ['Já existe uma tag com esse nome para a sua função.']})

        return attrs


class SocioSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False)

    class Meta:
        model = Socio
        fields = ['id', 'nome', 'cpf']

    def validate_nome(self, value):
        nome = str(value or '').strip()
        if not nome:
            raise serializers.ValidationError("O nome do sócio é obrigatório.")
        return nome

    def validate_cpf(self, value):
        cleaned_value = re.sub(r'\D', '', str(value or ''))
        if len(cleaned_value) != 11:
            raise serializers.ValidationError("O CPF do sócio deve conter 11 dígitos numéricos.")
        return cleaned_value


class HistoricoStatusEmpresaSerializer(serializers.ModelSerializer):
    alterado_por = serializers.CharField(source='alterado_por.username', read_only=True, allow_null=True)

    class Meta:
        model = HistoricoStatusEmpresa
        fields = ['id', 'tipo', 'status_anterior', 'novo_status', 'alterado_em', 'alterado_por']


class EmpresaSerializer(serializers.ModelSerializer):
    GRUPO_ATIVIDADE_CHOICES = {'SERVICO', 'COMERCIO', 'INDUSTRIA'}

    email = serializers.EmailField(required=False, allow_blank=True)
    socios = SocioSerializer(many=True, required=False)
    historico_status = HistoricoStatusEmpresaSerializer(many=True, read_only=True)
    tags = serializers.SerializerMethodField()
    tag_ids = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=Tag.objects.all(),
        required=False,
        source='tags',
        write_only=True,
    )

    class Meta:
        model = Empresa
        fields = [
            'id', 'nome', 'razao_social', 'cnpj', 'email', 'telefone', 'endereco',
            'numero', 'cep', 'cidade', 'bairro', 'uf', 'canal_envio', 'inicio_atividade',
            'cliente_desde', 'simples_nacional', 'regime_tributario', 'porte_empresa',
            'carteira_clientes', 'grupo_atividade', 'atividade', 'natureza_juridica',
            'anexo_simples', 'faturamento_12_meses', 'faturamento_mes', 'sem_movimento',
            'qtd_empregados', 'qtd_pro_labore', 'inss_20_sal', 'responsavel_pessoal',
            'responsavel_fiscal', 'responsavel_contabil', 'inss', 'fgts', 'folha',
            'honorario', 'monitorar_simples', 'usuarios', 'ativo', 'criado_em',
            'desativado_em', 'banco_emissor_boleto', 'valor_honorario', 'dia_vencimento_honorario',
            'juros_mora_taxa', 'multa_taxa', 'desconto_taxa', 'dias_para_desconto',
            'socios', 'tags', 'tag_ids', 'historico_status',
        ]
        read_only_fields = ['criado_em', 'desativado_em', 'historico_status']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get('request')
        self.fields['tag_ids'].queryset = visible_tags_for_request(request)

    def get_tags(self, obj):
        request = self.context.get('request')
        tags = getattr(obj, 'visible_tags_cache', None)
        if tags is None:
            visible_tag_ids = _get_request_visible_tag_ids(request)
            prefetched = getattr(obj, '_prefetched_objects_cache', {}).get('tags')
            if prefetched is not None:
                tags = prefetched
            else:
                tags = obj.tags.all()

            if visible_tag_ids is not None:
                tags = [tag for tag in tags if tag.id in visible_tag_ids]
        tags = sorted(tags, key=lambda tag: ((tag.nome or '').lower(), tag.cargo or '', tag.id))
        if getattr(getattr(request, 'user', None), 'cargo', None) == 'admin':
            tags = unique_tags_by_name(tags)
        return TagSerializer(tags, many=True, context=self.context).data

    def validate_grupo_atividade(self, value):
        if value in (None, ''):
            return []
        if not isinstance(value, list):
            raise serializers.ValidationError("Grupo de atividade deve ser uma lista.")

        grupos = []
        for item in value:
            grupo = str(item or '').strip().upper()
            if grupo not in self.GRUPO_ATIVIDADE_CHOICES:
                raise serializers.ValidationError("Grupo de atividade inválido.")
            if grupo not in grupos:
                grupos.append(grupo)

        return grupos

    def validate_nome(self, value):
        nome = normalizar_nome_empresa(value)
        if not nome:
            raise serializers.ValidationError(
                "Informe um nome com pelo menos uma letra ou número."
            )
        return nome

    def validate_cnpj(self, value):
        if not is_valid_cnpj(value):
            raise serializers.ValidationError(
                "CNPJ inválido. Informe 12 letras/números e 2 dígitos verificadores válidos."
            )
        return format_cnpj(value)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        instancia = getattr(self, 'instance', None)
        for departamento in ('pessoal', 'fiscal', 'contabil'):
            campo = f'responsavel_{departamento}'
            usuario = attrs.get(campo, getattr(instancia, campo, None) if instancia else None)
            if not usuario:
                continue
            administrador = usuario.is_staff or usuario.is_superuser or usuario.cargo == 'admin'
            if not administrador and usuario.cargo != departamento:
                raise serializers.ValidationError({
                    campo: f'O responsável deve ser administrador ou pertencer ao departamento {departamento}.'
                })
            if not usuario.is_active:
                raise serializers.ValidationError({campo: 'O responsável precisa estar ativo.'})
        return attrs

    def _sync_socios(self, empresa, socios_data):
        socios_data = socios_data or []
        existing_socios = {socio.id: socio for socio in empresa.socios.all()}
        kept_ids = set()
        cpfs_payload = set()

        for socio_data in socios_data:
            socio_id = socio_data.get('id')
            nome = socio_data.get('nome')
            cpf = socio_data.get('cpf')

            if cpf in cpfs_payload:
                raise serializers.ValidationError({'socios': ['Não é permitido repetir CPF entre os sócios da mesma empresa.']})
            cpfs_payload.add(cpf)

            if socio_id:
                socio = existing_socios.get(socio_id)
                if not socio:
                    raise serializers.ValidationError({'socios': [f'Sócio id={socio_id} não pertence à empresa informada.']})
                socio.nome = nome
                socio.cpf = cpf
                socio.save(update_fields=['nome', 'cpf', 'atualizado_em'])
                kept_ids.add(socio.id)
            else:
                novo_socio = Socio.objects.create(empresa=empresa, nome=nome, cpf=cpf)
                kept_ids.add(novo_socio.id)

        for socio_id, socio in existing_socios.items():
            if socio_id not in kept_ids:
                socio.delete()
        
    def validate_telefone(self, value):
        """
        Valida o campo telefone. Espera DDD (2 dígitos) + número (8 ou 9 dígitos).
        O 'value' aqui é o que foi enviado pelo frontend.
        """
        if not value: # Se, por algum motivo, um valor vazio passar pelas validações padrão do DRF
            raise serializers.ValidationError("O campo telefone é obrigatório.")

        # Remove todos os caracteres não numéricos (parênteses, espaços, traços)
        cleaned_value = re.sub(r'\D', '', str(value))

        # Verifica se o número limpo contém 10 ou 11 dígitos
        if not (cleaned_value.isdigit() and (len(cleaned_value) == 10 or len(cleaned_value) == 11)):
            raise serializers.ValidationError(
                "O telefone deve ser fornecido no formato DDD + Número (10 ou 11 dígitos numéricos). Ex: 22999998888 ou 2233334444."
            )
        
        # Retorna o número limpo (apenas DDD + Número) para ser usado nos métodos create/update
        return cleaned_value

    def _prefix_country_code(self, ddd_plus_number_str):
        """
        Adiciona o DDI '55' ao número de telefone.
        Espera que ddd_plus_number_str seja uma string de 10 ou 11 dígitos.
        """
        if ddd_plus_number_str: # Já deve ter sido validado por validate_telefone
            return '55' + ddd_plus_number_str
        return None # Não deve acontecer se o campo for obrigatório

    def create(self, validated_data):
        """
        Chamado ao criar uma nova Empresa.
        """
        socios_data = validated_data.pop('socios', [])
        telefone_ddd_num = validated_data.get('telefone') # Vem limpo de validate_telefone
        if telefone_ddd_num:
            validated_data['telefone'] = self._prefix_country_code(telefone_ddd_num)

        empresa = super().create(validated_data)
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if user and getattr(user, 'is_authenticated', False):
            empresa.historico_status.filter(
                tipo=HistoricoStatusEmpresa.TIPO_CADASTRO,
                alterado_por__isnull=True,
            ).update(alterado_por=user)
        self._sync_socios(empresa, socios_data)
        from .tarefas_automaticas import sincronizar_tarefas_automaticas
        sincronizar_tarefas_automaticas(empresa)
        return empresa

    def update(self, instance, validated_data):
        """
        Chamado ao atualizar uma Empresa existente.
        """
        socios_data = validated_data.pop('socios', None)
        previous_company_name = instance.nome
        next_company_name = validated_data.get('nome', previous_company_name)
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if 'ativo' in validated_data and user and getattr(user, 'is_authenticated', False):
            instance._status_alterado_por = user
        # Verifica se o campo 'telefone' foi incluído nos dados da requisição de atualização
        if 'telefone' in validated_data:
            telefone_ddd_num = validated_data.get('telefone') # Vem limpo de validate_telefone
            if telefone_ddd_num: # Se um novo valor (já validado como DDD+Num) foi fornecido
                validated_data['telefone'] = self._prefix_country_code(telefone_ddd_num)
            # Se telefone_ddd_num for None ou vazio e o campo fosse opcional, você trataria aqui.
            # Mas como tornamos obrigatório, validate_telefone não deve permitir isso.

        try:
            with transaction.atomic():
                instance = super().update(instance, validated_data)
                if socios_data is not None:
                    self._sync_socios(instance, socios_data)
                if next_company_name != previous_company_name:
                    rename_company_folder(instance, previous_company_name)
        except FileExistsError as exc:
            raise serializers.ValidationError({'nome': [str(exc)]}) from exc
        if hasattr(instance, '_status_alterado_por'):
            delattr(instance, '_status_alterado_por')
        from .tarefas_automaticas import sincronizar_tarefas_automaticas
        sincronizar_tarefas_automaticas(instance)
        return instance


class EmpresaCompactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Empresa
        fields = ['id', 'nome', 'cnpj', 'ativo']


class EmpresaListSerializer(serializers.ModelSerializer):
    tags = serializers.SerializerMethodField()

    class Meta:
        model = Empresa
        fields = [
            'id', 'nome', 'cnpj', 'email', 'telefone',
            'regime_tributario', 'porte_empresa', 'carteira_clientes',
            'ativo', 'criado_em', 'desativado_em', 'tags',
        ]

    def get_tags(self, obj):
        request = self.context.get('request')
        tags = getattr(obj, 'visible_tags_cache', None)
        if tags is None:
            visible_tag_ids = _get_request_visible_tag_ids(request)
            prefetched = getattr(obj, '_prefetched_objects_cache', {}).get('tags')
            tags = prefetched if prefetched is not None else obj.tags.all()
            if visible_tag_ids is not None:
                tags = [tag for tag in tags if tag.id in visible_tag_ids]

        tags = sorted(tags, key=lambda tag: ((tag.nome or '').lower(), tag.cargo or '', tag.id))
        if getattr(getattr(request, 'user', None), 'cargo', None) == 'admin':
            tags = unique_tags_by_name(tags)
        return TagSerializer(tags, many=True, context=self.context).data


class EmpresaOperationalListSerializer(EmpresaListSerializer):
    class Meta:
        model = Empresa
        fields = [
            'id',
            'nome',
            'cnpj',
            'email',
            'telefone',
            'endereco',
            'numero',
            'cep',
            'cidade',
            'bairro',
            'uf',
            'simples_nacional',
            'regime_tributario',
            'porte_empresa',
            'carteira_clientes',
            'grupo_atividade',
            'atividade',
            'natureza_juridica',
            'anexo_simples',
            'qtd_empregados',
            'qtd_pro_labore',
            'inss_20_sal',
            'inss',
            'fgts',
            'folha',
            'honorario',
            'monitorar_simples',
            'ativo',
            'criado_em',
            'desativado_em',
            'banco_emissor_boleto',
            'valor_honorario',
            'dia_vencimento_honorario',
            'juros_mora_taxa',
            'multa_taxa',
            'desconto_taxa',
            'dias_para_desconto',
            'tags',
        ]


class EmpresaAvulsaFaturamentoSerializer(serializers.ModelSerializer):
    inscricaoEstadual = serializers.CharField(source='inscricao_estadual', required=False, allow_blank=True, allow_null=True)

    class Meta:
        model = EmpresaAvulsaFaturamento
        fields = [
            'id',
            'nome',
            'cnpj',
            'inscricaoEstadual',
            'endereco',
            'numero',
            'bairro',
            'cidade',
            'uf',
            'cep',
            'regime',
            'criado_em',
            'atualizado_em',
        ]
        read_only_fields = ['id', 'criado_em', 'atualizado_em']

    def validate_nome(self, value):
        nome = str(value or '').strip()
        if not nome:
            raise serializers.ValidationError("O nome da empresa avulsa é obrigatório.")
        return nome

    def validate_cnpj(self, value):
        if value in (None, ''):
            return value
        if not is_valid_cnpj(value):
            raise serializers.ValidationError(
                "CNPJ inválido. Informe 12 letras/números e 2 dígitos verificadores válidos."
            )
        return format_cnpj(value)

    def validate_uf(self, value):
        if value in (None, ''):
            return value
        return str(value).strip().upper()[:2]

class DocumentosConstitutivosSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentosConstitutivos
        fields = ['id', 'nome_arquivo', 'nome_empresa', 'tipo_documento', 'caminho_arquivo']

class XMLSerializer(serializers.ModelSerializer):
    class Meta:
        model = XML
        fields = ['id', 'nome_arquivo', 'nome_empresa', 'cnpj_empresa', 'tipo_documento', 'caminho_arquivo', 'mes', 'ano']

class DepartamentoPessoalSerializer(serializers.ModelSerializer):
    class Meta:
        model = DepartamentoPessoal
        fields = ['id', 'nome_arquivo', 'nome_empresa', 'cnpj_empresa', 'tipo_documento', 'caminho_arquivo', 'mes', 'ano', 'entregue']

class SimplesNacionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = SimplesNacional
        fields = ['id', 'nome_arquivo', 'nome_empresa', 'cnpj_empresa', 'tipo_documento', 'caminho_arquivo', 'mes', 'ano', 'entregue']

class OutrosSerializer(serializers.ModelSerializer):
    class Meta:
        model = Outros
        fields = '__all__'


FOLDER_GROUP_LABELS = {
    'CONSTITUTIVOS': 'Constitutivos',
    'PESSOAL': 'Pessoal',
    'FISCAL': 'Fiscal',
    'CONTABIL': 'Contábil',
    'FINANCEIRO': 'Financeiro',
    'OUTROS': 'Outros',
}


def folder_location_label(folder_key, ano=None, mes=None):
    """Descreve a pasta como o usuário a vê, por exemplo "Pessoal › Guias (11/2026)"."""
    definition = FOLDER_DEFINITIONS.get(folder_key) or {}
    parts = definition.get('parts') or (folder_key,)
    group = FOLDER_GROUP_LABELS.get(parts[0], str(parts[0]).title())
    label = group if len(parts) == 1 else f"{group} › {definition.get('label', parts[-1])}"
    if ano and mes:
        label += f' ({mes}/{ano})'
    elif ano:
        label += f' ({ano})'
    return label


class DocumentoEmpresaSerializer(serializers.ModelSerializer):
    tipo_documento = serializers.PrimaryKeyRelatedField(
        queryset=TipoDocumento.objects.filter(ativo=True), required=False,
    )
    tipo_codigo = serializers.CharField(source='tipo_documento.codigo', read_only=True)
    tipo_nome = serializers.CharField(source='tipo_documento.nome', read_only=True)
    categoria = serializers.CharField(source='tipo_documento.categoria', read_only=True)

    class Meta:
        model = DocumentoEmpresa
        fields = [
            'id', 'empresa', 'tipo_documento', 'tipo_codigo', 'tipo_nome', 'categoria',
            'folder_key', 'nome_arquivo', 'caminho_arquivo', 'ano', 'mes', 'competencia',
            'entregue', 'origem', 'visivel_no_app', 'status', 'versao', 'checksum_sha256',
            'gerado_em', 'metadados', 'criado_em',
        ]
        read_only_fields = ['criado_em']
        # A restrição única do banco continua valendo; a checagem fica em
        # validate() para comparar já com pasta e período normalizados e para
        # explicar em português o que aconteceu.
        validators = []

    def validate(self, attrs):
        document_type = attrs.get('tipo_documento', getattr(self.instance, 'tipo_documento', None))
        folder_key = attrs.get('folder_key', getattr(self.instance, 'folder_key', None))
        if folder_key == 'outros':
            try:
                document_type = TipoDocumento.objects.get(codigo='outro', ativo=True)
            except TipoDocumento.DoesNotExist:
                raise serializers.ValidationError({
                    'folder_key': 'A configuração interna da pasta Outros não foi encontrada.',
                })
            attrs['tipo_documento'] = document_type
        if document_type:
            folder_key = document_type.folder_key
            attrs['folder_key'] = folder_key
        definition = FOLDER_DEFINITIONS.get(folder_key)
        if not definition:
            raise serializers.ValidationError({'folder_key': 'Pasta inválida.'})
        ano = str(attrs.get('ano') or '').strip()
        mes = str(attrs.get('mes') or '').zfill(2)
        if definition['period'] in ('annual', 'monthly') and not re.fullmatch(r'\d{4}', ano):
            raise serializers.ValidationError({'ano': 'Informe o ano com quatro dígitos.'})
        if definition['period'] == 'monthly' and (not mes.isdigit() or not 1 <= int(mes) <= 12):
            raise serializers.ValidationError({'mes': 'Informe um mês entre 01 e 12.'})
        attrs['ano'] = ano or None
        attrs['mes'] = mes if definition['period'] == 'monthly' else None
        if definition['period'] == 'none':
            attrs['ano'] = None
        if document_type and document_type.periodicidade == 'mensal' and attrs.get('ano') and attrs.get('mes'):
            attrs['competencia'] = f"{attrs['ano']}{attrs['mes']}"
        elif document_type and document_type.periodicidade == 'anual' and attrs.get('ano'):
            attrs['competencia'] = attrs['ano']
        else:
            attrs['competencia'] = ''
        self._reject_duplicate_name(attrs)
        return attrs

    def _reject_duplicate_name(self, attrs):
        instance = self.instance
        company = attrs.get('empresa', getattr(instance, 'empresa', None))
        name = attrs.get('nome_arquivo', getattr(instance, 'nome_arquivo', None))
        if not company or not name:
            return
        duplicates = DocumentoEmpresa.objects.filter(
            empresa=company,
            folder_key=attrs.get('folder_key'),
            nome_arquivo=name,
            ano=attrs.get('ano'),
            mes=attrs.get('mes'),
        )
        if instance is not None:
            duplicates = duplicates.exclude(pk=instance.pk)
        else:
            # A versão atual do mesmo tipo e competência não é duplicata: o
            # novo envio a substitui (ela vai para o histórico com outro nome).
            # Isso importa quando o arquivo recebe nome fixo pelo tipo, como
            # "Guia FGTS - 11-2026.pdf".
            document_type = attrs.get('tipo_documento')
            if (
                document_type
                and attrs.get('folder_key') not in ('outros', 'fiscal_xml')
                and not is_free_document_type(document_type.codigo)
            ):
                duplicates = duplicates.exclude(
                    tipo_documento=document_type,
                    competencia=attrs.get('competencia', ''),
                    status='disponivel',
                )
        if duplicates.exists():
            location = folder_location_label(attrs.get('folder_key'), attrs.get('ano'), attrs.get('mes'))
            raise serializers.ValidationError(
                f'Já existe um arquivo chamado "{name}" em {location}. Nada foi alterado. '
                'Se for o mesmo documento, ele já está salvo; se for outro, '
                'renomeie o arquivo antes de enviar.',
                code='arquivo_duplicado',
            )

    def create(self, validated_data):
        # Em multipart, o DRF interpreta um checkbox ausente como False. A tela
        # de upload não possui esse checkbox, portanto deve respeitar o padrão
        # do tipo em vez de ocultar silenciosamente o documento no aplicativo.
        if 'visivel_no_app' not in self.initial_data:
            document_type = validated_data.get('tipo_documento')
            validated_data['visivel_no_app'] = (
                document_type.visivel_app_padrao if document_type else True
            )

        document_type = validated_data.get('tipo_documento')
        company = validated_data.get('empresa')
        competence = validated_data.get('competencia', '')
        # A alteracao mais recente e sempre a versao publicada no aplicativo.
        if document_type and document_type.codigo == 'ultima_alteracao':
            validated_data['visivel_no_app'] = True
        # Cada arquivo XML representa um documento fiscal independente. Mesmo
        # quando empresa, tipo e competencia coincidem, o novo upload deve ser
        # acrescentado ao mes em vez de substituir o XML anterior. O tipo
        # "Outro" de cada pasta segue a mesma regra: quantidade ilimitada.
        if (
            validated_data.get('folder_key') in ('outros', 'fiscal_xml')
            or (document_type and is_free_document_type(document_type.codigo))
        ):
            return super().create(validated_data)

        current_documents = list(DocumentoEmpresa.objects.filter(
            empresa=company,
            tipo_documento=document_type,
            competencia=competence,
            status='disponivel',
        ).order_by('-versao', '-criado_em')) if document_type and company else []

        if not current_documents:
            return super().create(validated_data)

        previous = current_documents[0]
        validated_data['versao'] = max(item.versao for item in current_documents) + 1
        validated_data['documento_anterior'] = previous
        archived = []
        try:
            for item in current_documents:
                original_name = item.nome_arquivo
                archived_name = archived_document_name(item)
                rename_document_file(item, archived_name)
                archived.append((item, original_name, item.visivel_no_app))
                item.status = 'substituido'
                item.visivel_no_app = False
                item.save(update_fields=['status', 'visivel_no_app'])
            return super().create(validated_data)
        except Exception:
            for item, original_name, was_visible in reversed(archived):
                try:
                    rename_document_file(item, original_name)
                    item.status = 'disponivel'
                    item.visivel_no_app = was_visible
                    item.save(update_fields=['status', 'visivel_no_app'])
                except Exception:
                    logger.exception('Falha ao restaurar documento %s após erro na substituição.', item.pk)
            raise

# serializers.py
class HistoricoEnviosSerializer(serializers.ModelSerializer):
    nome_empresa = serializers.CharField(source='empresa.nome', read_only=True)

    class Meta:
        model = HistoricoEnvios
        fields = '__all__'

    def create(self, validated_data):
        remetente = validated_data.get('remetente', '')
        normalized_remetente = remetente.replace('+', '') if remetente.startswith('+') else remetente
        validated_data['remetente'] = normalized_remetente
        empresas = list(Empresa.objects.filter(telefone=normalized_remetente).only('id')[:2])
        empresa = empresas[0] if len(empresas) == 1 else None

        if len(empresas) > 1:
            logger.warning(
                f"Telefone {normalized_remetente} está associado a múltiplas empresas. "
                "O histórico não vai inferir automaticamente a empresa."
            )

        if empresa and 'empresa' not in validated_data:
            validated_data['empresa'] = empresa

        instance = super().create(validated_data)
        if not instance.empresa_id and empresa:
            instance.empresa = empresa
            instance.save()
        return instance

    def update(self, instance, validated_data):
        remetente = validated_data.get('remetente', instance.remetente)
        normalized_remetente = remetente.replace('+', '') if remetente.startswith('+') else remetente
        validated_data['remetente'] = normalized_remetente

        empresas = list(Empresa.objects.filter(telefone=normalized_remetente).only('id')[:2])
        empresa = empresas[0] if len(empresas) == 1 else None

        if len(empresas) > 1:
            logger.warning(
                f"Telefone {normalized_remetente} está associado a múltiplas empresas. "
                "O histórico não vai inferir automaticamente a empresa na atualização."
            )

        if empresa and 'empresa' not in validated_data:
            validated_data['empresa'] = empresa
        return super().update(instance, validated_data)
        
class FuncionarioSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, style={'input_type': 'password'})
    empresas_gerenciadas = serializers.PrimaryKeyRelatedField(many=True, queryset=Empresa.objects.all(), required=False)

    CARGO_CHOICES = [
        ('pessoal', 'Departamento Pessoal'),
        ('fiscal', 'Departamento Fiscal'),
        ('contabil', 'Departamento Contábil'),
        ('admin', 'Administrador'),
        ('cliente', 'Cliente do aplicativo'),
    ]

    class Meta:
        model = Funcionario
        fields = ['id', 'username', 'password', 'first_name', 'last_name', 'email', 'is_active', 'is_staff', 'is_superuser', 'theme', 'cargo', 'empresas_gerenciadas']
        extra_kwargs = {'password': {'write_only': True}}

    def validate_cargo(self, value):
        if not value:
            return 'pessoal'
        if value not in dict(self.CARGO_CHOICES).keys():
            raise serializers.ValidationError(
                "Cargo inválido. Escolha entre: 'pessoal', 'fiscal', 'contabil', 'admin' ou 'cliente'."
            )
        return value

    def create(self, validated_data):
        empresas_gerenciadas = validated_data.pop('empresas_gerenciadas', [])
        user = Funcionario.objects.create_user(
            username=validated_data['username'],
            email=validated_data.get('email', ''),
            first_name=validated_data.get('first_name', ''),
            last_name=validated_data.get('last_name', ''),
            password=validated_data['password'],
            cargo=validated_data.get('cargo', 'pessoal'),
            theme=validated_data.get('theme', 'light'),
        )
        user.is_active = validated_data.get('is_active', True)
        user.is_staff = validated_data.get('is_staff', False)
        if user.cargo != 'cliente':
            user.empresas_gerenciadas.set(empresas_gerenciadas)
        user.save()
        return user

    def update(self, instance, validated_data):
        logger.info(f"Dados validados recebidos: {validated_data}")
        empresas_gerenciadas = validated_data.pop('empresas_gerenciadas', None)
        instance.username = validated_data.get('username', instance.username)
        instance.email = validated_data.get('email', instance.email)
        instance.first_name = validated_data.get('first_name', instance.first_name)
        instance.last_name = validated_data.get('last_name', instance.last_name)
        instance.is_active = validated_data.get('is_active', instance.is_active)
        instance.is_staff = validated_data.get('is_staff', instance.is_staff)
        instance.cargo = validated_data.get('cargo', instance.cargo or 'pessoal')
        instance.theme = validated_data.get('theme', instance.theme or 'light')
        password = validated_data.get('password')
        if password:
            instance.set_password(password)
        if empresas_gerenciadas is not None:
            instance.empresas_gerenciadas.set(empresas_gerenciadas)
        instance.save()
        logger.info(f"Usuário salvo com cargo: {instance.cargo}")
        return instance


class PaginaSistemaSerializer(serializers.ModelSerializer):
    atualizado_por_nome = serializers.SerializerMethodField()
    acessivel = serializers.SerializerMethodField()

    class Meta:
        model = PaginaSistema
        fields = [
            'chave', 'nome', 'rota', 'secao', 'descricao', 'ativa',
            'permite_admin', 'permite_fiscal', 'permite_pessoal', 'permite_contabil',
            'gerenciavel', 'ordem', 'atualizado_em', 'atualizado_por_nome',
            'acessivel',
        ]
        read_only_fields = [
            'chave', 'nome', 'rota', 'descricao', 'gerenciavel',
            'ordem', 'atualizado_em', 'atualizado_por_nome', 'acessivel',
        ]

    def validate_secao(self, value):
        if value not in NAVBAR_SECTIONS:
            raise serializers.ValidationError('Categoria inválida para o navbar.')
        return value

    def get_atualizado_por_nome(self, obj):
        if not obj.atualizado_por:
            return None
        return obj.atualizado_por.get_full_name() or obj.atualizado_por.username

    def get_acessivel(self, obj):
        user = self.context['request'].user
        is_system_admin = user.is_staff or user.is_superuser
        if not obj.gerenciavel:
            return is_system_admin
        if not obj.ativa:
            return False
        cargo = 'admin' if is_system_admin else getattr(user, 'cargo', 'pessoal')
        return bool(getattr(obj, f'permite_{cargo}', False))
    
class PendenciaSerializer(serializers.ModelSerializer):
    empresa = EmpresaSerializer(read_only=True)
    
    class Meta:
        model = Pendencia
        fields = ['id', 'empresa', 'tipo', 'data_criacao']

class NotificacaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notificacao
        fields = ['id', 'destinatario', 'mensagem', 'lida', 'timestamp']


class UltimoResultadoSessaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = UltimoResultadoSessao
        fields = ['batch_summary', 'atualizado_em']


class BoletoBBSerializer(serializers.ModelSerializer):
    empresa_nome = serializers.CharField(source='empresa.nome', read_only=True)

    class Meta:
        model = BoletoBB
        fields = [
            'id', 'empresa', 'empresa_nome', 'numero_convenio', 'carteira', 'variacao_carteira',
            'numero_operacao', 'numero_titulo_cliente', 'nosso_numero',
            'linha_digitavel', 'codigo_barra', 'valor_original', 'valor_pago',
            'data_vencimento', 'data_pagamento', 'status',
            'payload_registro', 'payload_baixa',
            'criado_em', 'atualizado_em',
        ]
