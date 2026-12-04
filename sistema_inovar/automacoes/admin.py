from django.contrib import admin

from .models import (
    ConfiguracaoIntegracao, DecisaoAprovacao, EventoWebhook, RegistroAuditoria, SolicitacaoAutomacao, VinculoDominio,
)


@admin.register(VinculoDominio)
class VinculoDominioAdmin(admin.ModelAdmin):
    list_display = ('empresa', 'codigo_dominio', 'cnpj', 'status', 'ultima_validacao')
    list_filter = ('status',)
    search_fields = ('empresa__nome', 'codigo_dominio', 'cnpj')
    raw_id_fields = ('empresa', 'validado_por_solicitacao', 'atualizado_por')


@admin.register(SolicitacaoAutomacao)
class SolicitacaoAutomacaoAdmin(admin.ModelAdmin):
    list_display = ('id', 'tipo', 'empresa', 'solicitante', 'status', 'write_state', 'solicitada_em')
    list_filter = ('status', 'tipo', 'acesso')
    search_fields = ('job_id', 'referencia', 'empresa__nome', 'codigo_dominio')
    raw_id_fields = ('empresa', 'solicitante', 'atividade', 'repete')
    readonly_fields = ('referencia', 'job_id', 'ultima_sequencia', 'correlation_id')


@admin.register(DecisaoAprovacao)
class DecisaoAprovacaoAdmin(admin.ModelAdmin):
    list_display = ('solicitacao', 'usuario', 'decisao', 'resultado', 'decidida_em')
    raw_id_fields = ('solicitacao', 'usuario')


@admin.register(EventoWebhook)
class EventoWebhookAdmin(admin.ModelAdmin):
    list_display = ('event_id', 'tipo', 'job_id', 'sequencia', 'status', 'recebido_em')
    list_filter = ('status', 'tipo')
    search_fields = ('event_id', 'job_id')
    raw_id_fields = ('solicitacao',)


@admin.register(RegistroAuditoria)
class RegistroAuditoriaAdmin(admin.ModelAdmin):
    list_display = ('criado_em', 'usuario', 'operacao', 'resultado', 'empresa')
    list_filter = ('operacao', 'resultado')
    raw_id_fields = ('usuario', 'empresa', 'solicitacao')


admin.site.register(ConfiguracaoIntegracao)
