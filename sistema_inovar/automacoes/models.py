"""Registros locais da integração com o Contech Agent.

O Contech é a fonte da verdade do estado operacional das tarefas. O Inovar guarda só o
necessário para consulta, histórico, isolamento entre funcionários/empresas e relatórios.
Capturas de tela e logs técnicos ficam no Contech (o Inovar faz proxy das evidências).
"""
import uuid

from django.conf import settings
from django.db import models

from . import estados


class VinculoDominio(models.Model):
    """Código da empresa do Inovar no Domínio. Não duplica o cadastro da empresa."""

    STATUS_ATIVO = 'ativo'
    STATUS_INATIVO = 'inativo'
    STATUS_CHOICES = [(STATUS_ATIVO, 'Ativo'), (STATUS_INATIVO, 'Inativo')]

    empresa = models.OneToOneField('empresas.Empresa', on_delete=models.CASCADE, related_name='vinculo_dominio')
    codigo_dominio = models.CharField(max_length=10)
    cnpj = models.CharField(max_length=14)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_ATIVO)
    ultima_validacao = models.DateTimeField(null=True, blank=True)
    validado_por_solicitacao = models.ForeignKey(
        'SolicitacaoAutomacao', null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    atualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )

    class Meta:
        verbose_name = 'Vínculo com o Domínio'
        verbose_name_plural = 'Vínculos com o Domínio'

    def __str__(self):
        return f'{self.empresa} → Domínio {self.codigo_dominio}'

    @property
    def valido(self):
        return self.status == self.STATUS_ATIVO and bool(self.codigo_dominio) and len(self.cnpj or '') == 14


class SolicitacaoAutomacao(models.Model):
    """Pedido de automação feito no Inovar e a referência da tarefa no Contech."""

    referencia = models.UUIDField(default=uuid.uuid4, unique=True, editable=False,
                                  help_text='externalReference e Idempotency-Key enviados ao Contech.')
    job_id = models.CharField(max_length=64, unique=True, null=True, blank=True)

    empresa = models.ForeignKey('empresas.Empresa', null=True, blank=True, on_delete=models.PROTECT,
                                related_name='automacoes')
    # Cópia do que foi enviado: o histórico não muda se o vínculo for alterado depois.
    codigo_dominio = models.CharField(max_length=10, blank=True, default='')
    cnpj = models.CharField(max_length=14, blank=True, default='')
    carteira = models.CharField(max_length=20, blank=True, default='',
                                help_text='Carteira/escritório da empresa no momento do pedido.')
    solicitante = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='automacoes')
    atividade = models.ForeignKey('empresas.Atividade', null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name='automacoes')
    repete = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='repeticoes')

    tipo = models.CharField(max_length=64)
    titulo = models.CharField(max_length=200, blank=True, default='')
    versao_automacao = models.CharField(max_length=20, blank=True, default='')
    acesso = models.CharField(max_length=10, default='READ')
    modo_execucao = models.CharField(max_length=20, default='READ_ONLY')
    experimental = models.BooleanField(default=False)
    parametros = models.JSONField(default=dict, blank=True)

    status = models.CharField(max_length=30, default=estados.ENVIANDO, db_index=True)
    write_state = models.CharField(max_length=20, blank=True, default='')
    progresso = models.PositiveSmallIntegerField(default=0)
    progresso_variou = models.BooleanField(default=False)
    mensagem = models.CharField(max_length=300, blank=True, default='')
    ultima_sequencia = models.PositiveIntegerField(default=0)

    resumo_resultado = models.CharField(max_length=300, blank=True, default='')
    resultado = models.JSONField(null=True, blank=True)
    resultado_obtido = models.BooleanField(default=False)
    divergencias = models.PositiveSmallIntegerField(default=0)
    erro_codigo = models.CharField(max_length=60, blank=True, default='')
    erro_mensagem = models.CharField(max_length=500, blank=True, default='')

    approval_id = models.CharField(max_length=64, blank=True, default='')
    proposal_hash = models.CharField(max_length=128, blank=True, default='')
    proposta = models.JSONField(null=True, blank=True)
    resumo_proposta = models.CharField(max_length=500, blank=True, default='')
    aprovacao_expira_em = models.DateTimeField(null=True, blank=True)

    notificacoes_enviadas = models.JSONField(default=list, blank=True)
    tentativas_envio = models.PositiveSmallIntegerField(default=0)
    correlation_id = models.CharField(max_length=64, blank=True, default='')

    solicitada_em = models.DateTimeField(auto_now_add=True, db_index=True)
    enviada_em = models.DateTimeField(null=True, blank=True)
    iniciada_em = models.DateTimeField(null=True, blank=True)
    concluida_em = models.DateTimeField(null=True, blank=True)
    atualizada_em = models.DateTimeField(auto_now=True)
    sincronizada_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-solicitada_em', '-id']
        verbose_name = 'Solicitação de automação'
        verbose_name_plural = 'Solicitações de automação'
        indexes = [
            models.Index(fields=['empresa', '-solicitada_em'], name='autom_empresa_data_idx'),
            models.Index(fields=['solicitante', '-solicitada_em'], name='autom_solic_data_idx'),
        ]
        permissions = [
            ('visualizar_automacoes', 'Pode visualizar automações'),
            ('solicitar_leitura', 'Pode solicitar automações de leitura'),
            ('solicitar_escrita', 'Pode solicitar automações de escrita'),
            ('aprovar_alteracoes', 'Pode aprovar alterações propostas pelas automações'),
            ('controlar_execucao', 'Pode cancelar, pausar e retomar automações'),
            ('ver_evidencias', 'Pode ver as evidências (capturas de tela) das automações'),
            ('ver_custos', 'Pode ver o custo estimado das automações'),
            ('configurar_integracao', 'Pode configurar a integração e os vínculos com o Domínio'),
        ]

    def __str__(self):
        return f'{self.tipo} #{self.pk} ({self.status})'

    @property
    def ativa(self):
        return self.status in estados.ATIVOS

    @property
    def aprovacao_pendente(self):
        return self.status == estados.WAITING_APPROVAL and bool(self.approval_id and self.proposal_hash)


class DecisaoAprovacao(models.Model):
    """Registro, no Inovar, de cada decisão humana sobre uma proposta de alteração."""

    DECISAO_CHOICES = [('aprovar', 'Aprovar'), ('rejeitar', 'Rejeitar')]
    RESULTADO_CHOICES = [('aceita', 'Aceita pelo Contech'), ('recusada', 'Recusada pelo Contech'),
                         ('desatualizada', 'Proposta desatualizada')]

    solicitacao = models.ForeignKey(SolicitacaoAutomacao, on_delete=models.CASCADE, related_name='decisoes')
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    decisao = models.CharField(max_length=10, choices=DECISAO_CHOICES)
    approval_id = models.CharField(max_length=64)
    proposal_hash = models.CharField(max_length=128)
    alteracoes = models.JSONField(default=list, blank=True)
    motivo = models.CharField(max_length=2000, blank=True, default='')
    resultado = models.CharField(max_length=15, choices=RESULTADO_CHOICES)
    mensagem = models.CharField(max_length=500, blank=True, default='')
    decidida_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-decidida_em']


class EventoWebhook(models.Model):
    """Eventos recebidos por webhook, para deduplicação (entrega "ao menos uma vez")."""

    STATUS_CHOICES = [('recebido', 'Recebido'), ('processado', 'Processado'), ('ignorado', 'Ignorado'),
                      ('erro', 'Erro')]

    event_id = models.CharField(max_length=64, unique=True)
    tipo = models.CharField(max_length=60)
    job_id = models.CharField(max_length=64, db_index=True)
    sequencia = models.PositiveIntegerField(default=0)
    solicitacao = models.ForeignKey(SolicitacaoAutomacao, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='eventos_webhook')
    payload = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='recebido', db_index=True)
    motivo = models.CharField(max_length=200, blank=True, default='')
    recebido_em = models.DateTimeField(auto_now_add=True)
    processado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-recebido_em']


class ConfiguracaoIntegracao(models.Model):
    """Ajustes da integração feitos pela tela (a chave de API fica só no ambiente)."""

    tipos_experimentais_liberados = models.JSONField(
        default=list, blank=True,
        help_text='Automações ainda não validadas no Domínio liberadas para teste por um administrador.',
    )
    cursor_eventos = models.DateTimeField(null=True, blank=True)
    eventos_consultados_em = models.DateTimeField(null=True, blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    atualizado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name='+')

    class Meta:
        verbose_name = 'Configuração da integração'

    @classmethod
    def atual(cls):
        config, _ = cls.objects.get_or_create(pk=1)
        return config


class RegistroAuditoria(models.Model):
    """Trilha das ações dos funcionários no módulo. Nunca guarda a chave de API."""

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name='+')
    empresa = models.ForeignKey('empresas.Empresa', null=True, blank=True, on_delete=models.SET_NULL,
                                related_name='+')
    solicitacao = models.ForeignKey(SolicitacaoAutomacao, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='auditoria')
    operacao = models.CharField(max_length=60)
    resultado = models.CharField(max_length=20, default='sucesso')
    detalhes = models.JSONField(default=dict, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-criado_em']
