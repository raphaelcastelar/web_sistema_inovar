from django.urls import path

from . import views

urlpatterns = [
    path('permissoes/', views.minhas_permissoes, name='autom_permissoes'),
    path('situacao/', views.situacao, name='autom_situacao'),
    path('catalogo/', views.catalogo_view, name='autom_catalogo'),
    path('modelos/', views.modelos, name='autom_modelos'),
    path('painel/', views.painel, name='autom_painel'),
    path('custos/', views.custos, name='autom_custos'),
    path('configuracao/', views.configuracao, name='autom_configuracao'),

    path('empresas/', views.empresas, name='autom_empresas'),
    path('empresas/<int:empresa_id>/vinculo/', views.vinculo, name='autom_vinculo'),
    path('empresas/<int:empresa_id>/cadastro-dominio/', views.cadastro_dominio_previa, name='autom_cadastro_dominio'),

    path('solicitacoes/', views.solicitacoes, name='autom_solicitacoes'),
    path('solicitacoes/<int:solicitacao_id>/', views.solicitacao_detalhe, name='autom_solicitacao'),
    path('solicitacoes/<int:solicitacao_id>/aprovar/', views.aprovar, name='autom_aprovar'),
    path('solicitacoes/<int:solicitacao_id>/rejeitar/', views.rejeitar, name='autom_rejeitar'),
    path('solicitacoes/<int:solicitacao_id>/repetir/', views.repetir, name='autom_repetir'),
    path('solicitacoes/<int:solicitacao_id>/evidencias/<str:evidencia_id>/', views.evidencia, name='autom_evidencia'),
    path('solicitacoes/<int:solicitacao_id>/<slug:acao>/', views.controlar, name='autom_controlar'),
]
