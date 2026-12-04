from datetime import timedelta
from pathlib import Path

from decouple import config


BASE_DIR = Path(__file__).resolve().parent.parent


def csv_config(name, default=''):
    value = config(name, default=default)
    return [item.strip() for item in value.split(',') if item.strip()]


def bool_config(name, default=False):
    default_value = 'true' if default else 'false'
    value = str(config(name, default=default_value)).strip().lower()
    if value in ('1', 'true', 'yes', 'on'):
        return True
    if value in ('0', 'false', 'no', 'off', 'release', 'prod', 'production'):
        return False
    return default


SECRET_KEY = config('SECRET_KEY', default='django-insecure-local-dev-only-change-me')
DEBUG = bool_config('DEBUG', default=False)

ALLOWED_HOSTS = csv_config('ALLOWED_HOSTS', default='localhost,127.0.0.1')
CSRF_TRUSTED_ORIGINS = csv_config('CSRF_TRUSTED_ORIGINS')

CORS_ALLOW_ALL_ORIGINS = bool_config('CORS_ALLOW_ALL_ORIGINS', default=False)
CORS_ALLOWED_ORIGINS = csv_config(
    'CORS_ALLOWED_ORIGINS',
    default='http://localhost:3000,http://127.0.0.1:3000',
)


INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework_simplejwt',
    'empresas',
    'monitor_fiscal',
    'automacoes',
    'corsheaders',
    'django_filters',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'sistema_inovar.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'sistema_inovar.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': config('POSTGRES_DB', default='sistema_inovar_web'),
        'USER': config('POSTGRES_USER', default='postgres'),
        'PASSWORD': config('POSTGRES_PASSWORD', default=''),
        'HOST': config('POSTGRES_HOST', default='127.0.0.1'),
        'PORT': config('POSTGRES_PORT', default='5432'),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=5),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=30),
    'ROTATE_REFRESH_TOKENS': False,
    'BLACKLIST_AFTER_ROTATION': False,
}

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = config('STATIC_ROOT', default=str(BASE_DIR / 'staticfiles'))

MEDIA_URL = '/media/'
MEDIA_ROOT = config('MEDIA_ROOT', default=str(BASE_DIR / 'media'))

# Caminhos do armazenamento principal na Droplet e do backup físico. MEDIA_ROOT
# continua sendo a configuração que determina onde a aplicação opera.
CLOUD_MEDIA_ROOT = config('CLOUD_MEDIA_ROOT', default='/srv/sistema-inovar/arquivos')
PHYSICAL_BACKUP_ROOT = config(
    'PHYSICAL_BACKUP_ROOT',
    default='/mnt/servidor-inovar/SISTEMA INOVAR',
)

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
AUTH_USER_MODEL = 'empresas.Funcionario'

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
}

EMAIL_REMETENTE = config('EMAIL_REMETENTE', default='default_email@example.com')
EMAIL_SENHA_APP = config('EMAIL_SENHA_APP', default='')

SERPRO_CONSUMER_KEY = config('SERPRO_CONSUMER_KEY', default='')
SERPRO_CONSUMER_SECRET = config('SERPRO_CONSUMER_SECRET', default='')
SERPRO_CERT_PASSWORD = config('SERPRO_CERT_PASSWORD', default='')
SERPRO_AUTH_URL = config('SERPRO_AUTH_URL', default='https://autenticacao.sapi.serpro.gov.br/authenticate')
SERPRO_GATEWAY_URL = config('SERPRO_GATEWAY_URL', default='https://gateway.apiserpro.serpro.gov.br/integra-contador/v1')
SERPRO_TOKEN_URL = config('SERPRO_TOKEN_URL', default='https://gateway.apiserpro.serpro.gov.br/integra-contador/v1/token')
SERPRO_API_URL = config('SERPRO_API_URL', default='https://gateway.apiserpro.serpro.gov.br/integra-contador-trial/v1/Consultar')
SERPRO_CERT_PUBLIC_PATH = config('SERPRO_CERT_PUBLIC_PATH', default='')
SERPRO_CERT_PRIVATE_KEY_PATH = config('SERPRO_CERT_PRIVATE_KEY_PATH', default='')
MEU_ESCRITORIO_CNPJ = config('MEU_ESCRITORIO_CNPJ', default='')

WHATSAPP_ACCESS_TOKEN = config('WHATSAPP_ACCESS_TOKEN', default='')
WHATSAPP_PHONE_NUMBER_ID = config('WHATSAPP_PHONE_NUMBER_ID', default='')
WHATSAPP_API_VERSION = config('WHATSAPP_API_VERSION', default='v20.0')
WHATSAPP_TEMPLATE_NAME_DOCS = config('WHATSAPP_TEMPLATE_NAME_DOCS', default='envio_documento_com_contato')

BB_API_BASE_URL = config('BB_API_BASE_URL', default='https://api.bb.com.br/cobrancas/v2')
BB_OAUTH_URL = config('BB_OAUTH_URL', default='https://oauth.bb.com.br/oauth/token')
BB_CLIENT_ID = config('BB_CLIENT_ID', default='')
BB_CLIENT_SECRET = config('BB_CLIENT_SECRET', default='')
BB_DEVELOPER_APPLICATION_KEY = config('BB_DEVELOPER_APPLICATION_KEY', default='')
BB_SCOPE = config('BB_SCOPE', default='')
BB_BANK_CODE_WITH_DV = config('BB_BANK_CODE_WITH_DV', default='001-9')
BB_WEBHOOK_TOKEN = config('BB_WEBHOOK_TOKEN', default='')

# Banco Inter - API Cobranca v3 (Boleto com Pix). Os arquivos de mTLS ficam
# fora do versionamento e os caminhos devem ser sobrescritos no servidor.
INTER_API_BASE_URL = config(
    'INTER_API_BASE_URL',
    default='https://cdpj.partners.bancointer.com.br/cobranca/v3',
)
INTER_OAUTH_URL = config(
    'INTER_OAUTH_URL',
    default='https://cdpj.partners.bancointer.com.br/oauth/v2/token',
)
INTER_CLIENT_ID = config('INTER_CLIENT_ID', default='')
INTER_CLIENT_SECRET = config('INTER_CLIENT_SECRET', default='')
INTER_SCOPE = config(
    'INTER_SCOPE',
    default='boleto-cobranca.read boleto-cobranca.write',
)
INTER_CERT_PATH = config(
    'INTER_CERT_PATH',
    default=str(BASE_DIR.parent / 'chaves' / 'Inter API_Certificado.crt'),
)
INTER_KEY_PATH = config(
    'INTER_KEY_PATH',
    default=str(BASE_DIR.parent / 'chaves' / 'Inter API_Chave.key'),
)
INTER_CONTA_CORRENTE = config('INTER_CONTA_CORRENTE', default='')
INTER_REQUEST_TIMEOUT = config('INTER_REQUEST_TIMEOUT', default=30, cast=int)
INTER_DIAS_AGENDA = config('INTER_DIAS_AGENDA', default=60, cast=int)
INTER_WEBHOOK_TOKEN = config('INTER_WEBHOOK_TOKEN', default='')

WKHTMLTOPDF_PATH = config('WKHTMLTOPDF_PATH', default='/usr/bin/wkhtmltopdf')

# Monitor Fiscal - captura direta nos serviços oficiais (SEFAZ/AN, ADN NFS-e).
# Chave Fernet obrigatória para armazenar certificados digitais (nunca versionar).
MONITOR_FISCAL_CHAVE_CRIPTOGRAFIA = config('MONITOR_FISCAL_CHAVE_CRIPTOGRAFIA', default='')
# Ambiente fiscal da SEFAZ: 1 = produção, 2 = homologação. A instalação de homologação
# do sistema deve usar AMBIENTE_PADRAO=2 e AMBIENTES_PERMITIDOS=2.
MONITOR_FISCAL_AMBIENTE_PADRAO = config('MONITOR_FISCAL_AMBIENTE_PADRAO', default=1, cast=int)
MONITOR_FISCAL_AMBIENTES_PERMITIDOS = [
    int(valor) for valor in csv_config('MONITOR_FISCAL_AMBIENTES_PERMITIDOS', default='1,2') if valor.isdigit()
]
# Cadeia de ACs para validar os servidores governamentais (ex.: cadeia ICP-Brasil em PEM).
MONITOR_FISCAL_CA_BUNDLE = config('MONITOR_FISCAL_CA_BUNDLE', default='')
MONITOR_FISCAL_TIMEOUT = config('MONITOR_FISCAL_TIMEOUT', default=60, cast=int)
MONITOR_FISCAL_INTERVALO_SEM_DOCUMENTOS_MIN = config('MONITOR_FISCAL_INTERVALO_SEM_DOCUMENTOS_MIN', default=60, cast=int)
MONITOR_FISCAL_BLOQUEIO_CONSUMO_INDEVIDO_MIN = config('MONITOR_FISCAL_BLOQUEIO_CONSUMO_INDEVIDO_MIN', default=60, cast=int)
MONITOR_FISCAL_MAX_LOTES_POR_EXECUCAO = config('MONITOR_FISCAL_MAX_LOTES_POR_EXECUCAO', default=20, cast=int)
MONITOR_FISCAL_CONSULTAS_PONTUAIS_POR_HORA = config('MONITOR_FISCAL_CONSULTAS_PONTUAIS_POR_HORA', default=20, cast=int)
MONITOR_FISCAL_TRAVA_EXECUCAO_MIN = config('MONITOR_FISCAL_TRAVA_EXECUCAO_MIN', default=15, cast=int)
MONITOR_FISCAL_EXECUCOES_PARALELAS = config('MONITOR_FISCAL_EXECUCOES_PARALELAS', default=4, cast=int)
# Sobrescrita de endereços (ex.: homologação do CT-e após confirmação no portal oficial):
# {'CTE_DISTRIBUICAO': {2: 'https://...'}}
MONITOR_FISCAL_ENDPOINTS = {}
_mf_cte_hom = config('MONITOR_FISCAL_CTE_DISTRIBUICAO_HOMOLOGACAO', default='')
if _mf_cte_hom:
    MONITOR_FISCAL_ENDPOINTS['CTE_DISTRIBUICAO'] = {2: _mf_cte_hom}
# Nomes de parâmetros da API do ADN, ajustáveis após conferência no Swagger oficial.
MONITOR_FISCAL_ADN_PARAMETROS = {
    'cnpj': config('MONITOR_FISCAL_ADN_PARAM_CNPJ', default='cnpjConsulta'),
    'lote': config('MONITOR_FISCAL_ADN_PARAM_LOTE', default='lote'),
}

# Integração com a Domínio (Thomson Reuters/Onvio): envio dos XMLs à Escrita Fiscal.
# Client ID/Secret são do sistema parceiro (programa de parceiros da Domínio); a chave de
# cada empresa é gerada pelo escritório no Onvio e cadastrada na tela. Token, audience e
# ativação conferidos no suporte Domínio (solução 8476); envio e consulta do lote ainda
# dependem da especificação/Postman do programa de parceiros.
DOMINIO_CLIENT_ID = config('DOMINIO_CLIENT_ID', default='')
DOMINIO_CLIENT_SECRET = config('DOMINIO_CLIENT_SECRET', default='')
DOMINIO_AUDIENCE = config('DOMINIO_AUDIENCE', default='409f91f6-dc17-44c8-a5d8-e0a1bafd8b67')  # suporte Domínio 8476
# O passo a passo do suporte mostra client_id/secret no corpo e também em Basic Auth; corpo é o padrão.
DOMINIO_TOKEN_BASIC_AUTH = config('DOMINIO_TOKEN_BASIC_AUTH', default=False, cast=bool)
DOMINIO_URL_TOKEN = config('DOMINIO_URL_TOKEN', default='https://auth.thomsonreuters.com/oauth/token')
DOMINIO_URL_ATIVACAO = config(
    'DOMINIO_URL_ATIVACAO', default='https://api.onvio.com.br/dominio/integration/v1/activation/enable')
DOMINIO_URL_INFO_CHAVE = config(
    'DOMINIO_URL_INFO_CHAVE', default='https://api.onvio.com.br/dominio/integration/v1/activation/info')
DOMINIO_URL_ENVIO = config('DOMINIO_URL_ENVIO', default='https://api.onvio.com.br/dominio/invoice/v3/batches')
DOMINIO_URL_CONSULTA = config(
    'DOMINIO_URL_CONSULTA', default='https://api.onvio.com.br/dominio/invoice/v3/batches/{id}')
DOMINIO_TIMEOUT = config('DOMINIO_TIMEOUT', default=60, cast=int)
# Ambientes fiscais dos documentos que podem ir à Domínio. Documentos de homologação da
# SEFAZ (2) não têm valor fiscal e nunca devem chegar à Escrita Fiscal de um cliente.
DOMINIO_AMBIENTES_DOCUMENTO = [
    int(valor) for valor in csv_config('DOMINIO_AMBIENTES_DOCUMENTO', default='1') if valor.isdigit()
]
DOMINIO_ENVIOS_POR_EXECUCAO = config('DOMINIO_ENVIOS_POR_EXECUCAO', default=200, cast=int)

# Automações no Domínio pelo Contech Agent (mesma Droplet, Docker, somente 127.0.0.1:8010).
# A chave de API (ctk_<id>_<segredo>) é fornecida pela equipe Contech com os escopos
# jobs:read, jobs:write, jobs:approve e usage:read. Nunca versionar nem gravar no banco.
CONTECH_AGENT_ENABLED = bool_config('CONTECH_AGENT_ENABLED', default=False)
CONTECH_AGENT_BASE_URL = config('CONTECH_AGENT_BASE_URL', default='http://127.0.0.1:8010/api/v1')
CONTECH_AGENT_API_KEY = config('CONTECH_AGENT_API_KEY', default='')
# Segredo devolvido uma única vez pelo Contech no registro do webhook (whsec_...).
CONTECH_AGENT_WEBHOOK_SECRET = config('CONTECH_AGENT_WEBHOOK_SECRET', default='')
CONTECH_AGENT_TIMEOUT = config('CONTECH_AGENT_TIMEOUT', default=15, cast=int)
# Retentativas automáticas somente de leituras (GET).
CONTECH_AGENT_GET_RETRIES = config('CONTECH_AGENT_GET_RETRIES', default=2, cast=int)
# Espera máxima (s) honrando Retry-After de um HTTP 429 dentro de uma requisição.
CONTECH_AGENT_MAX_RETRY_AFTER = config('CONTECH_AGENT_MAX_RETRY_AFTER', default=5, cast=int)
