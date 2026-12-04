from django.contrib import admin
from django.urls import path, include
from rest_framework import routers
from empresas.views import (
    EmpresaViewSet, EmpresaAvulsaFaturamentoViewSet, DocumentosConstitutivosViewSet, XMLViewSet,
    DepartamentoPessoalViewSet, SimplesNacionalViewSet, OutrosViewSet, DocumentoEmpresaViewSet,
    enviar_email, HistoricoEnviosViewSet, FuncionarioViewSet,
    current_user,  gerar_e_enviar_das_view, NotificacaoViewSet, BoletoBBViewSet, TagViewSet,
    AtividadeViewSet, BlocoExecucaoViewSet
)
from django.conf import settings
from django.conf.urls.static import static
from automacoes.webhook import receber as webhook_contech_agent
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)

router = routers.DefaultRouter()
router.register(r'empresas', EmpresaViewSet, basename='empresas')
router.register(r'empresas-avulsas-faturamento', EmpresaAvulsaFaturamentoViewSet, basename='empresas-avulsas-faturamento')
router.register(r'documentos-constitutivos', DocumentosConstitutivosViewSet)
router.register(r'xml', XMLViewSet)
router.register(r'departamento-pessoal', DepartamentoPessoalViewSet)
router.register(r'simples-nacional', SimplesNacionalViewSet)
router.register(r'outros', OutrosViewSet)
router.register(r'documentos-empresa', DocumentoEmpresaViewSet, basename='documentos-empresa')
router.register(r'historico-envios', HistoricoEnviosViewSet, basename='historicoenvios')
router.register(r'funcionarios', FuncionarioViewSet, basename='funcionarios')
router.register(r'notificacoes', NotificacaoViewSet, basename='notificacao')
router.register(r'boletos-bb', BoletoBBViewSet, basename='boletos-bb')
router.register(r'tags', TagViewSet, basename='tags')
router.register(r'atividades', AtividadeViewSet, basename='atividades')
router.register(r'blocos-execucao', BlocoExecucaoViewSet, basename='blocos-execucao')

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/mobile/', include('empresas.mobile_urls')),
    path('api/monitor-fiscal/', include('monitor_fiscal.urls')),
    path('api/automacoes/', include('automacoes.urls')),
    path('api/webhook/contech-agent/', webhook_contech_agent, name='webhook_contech_agent'),
    path('api/', include(router.urls)),
    path('api/', include('empresas.urls')),
    path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('api/current-user/', current_user, name='current-user'),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
