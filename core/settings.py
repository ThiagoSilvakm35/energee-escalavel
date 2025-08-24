from pathlib import Path
from django.contrib.messages import constants
import os
import sys
from dotenv import load_dotenv
from datetime import timedelta

# Import debugpy apenas se disponível (para debugging)
try:
    import debugpy
    if os.getenv("RUN_MAIN") == "true": 
        debugpy.listen(("0.0.0.0", 5680))  
except ImportError:
    # debugpy não está disponível, continuar sem ele
    pass

# Carrega as variáveis do arquivo .env
load_dotenv()

APPEND_SLASH = False

STORAGES = {
    "default": {
        "BACKEND": "storages.backends.s3boto3.S3Boto3Storage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}


# Configuração do broker do Celery (Redis)
CELERY_BROKER_URL = 'redis://redis_v2:6379/0'
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_TIMEZONE = 'America/Sao_Paulo'
CELERY_ENABLE_UTC = True

# Configurações do Django usando as variáveis do .env
SECRET_KEY = os.getenv('DJANGO_SECRET_KEY')
DEBUG = True  # Temporariamente ativado para depuração

BASE_DIR = Path(__file__).resolve().parent.parent

PROJECT_ROOT = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(PROJECT_ROOT, '../apps'))

ALLOWED_HOSTS = [
    '185.139.1.143',
    'painel.energee.com.br',
    'www.painel.energee.com.br',
    '127.0.0.1',
    'localhost',
    '3d1e-201-150-148-225.ngrok-free.app',  # ngrok atual
]  

# Permitir qualquer subdomínio do ngrok em desenvolvimento
if DEBUG:
    ALLOWED_HOSTS += ['.ngrok-free.app']

CSRF_TRUSTED_ORIGINS = [
    'https://painel.energee.com.br',
    'http://185.139.1.143:8100',
    'https://07eb-201-150-148-225.ngrok-free.app',  # Ngrok para desenvolvimento
]


# Configurações do AWS S3
AWS_ACCESS_KEY_ID = os.getenv('AWS_ACCESS_KEY_ID')
AWS_SECRET_ACCESS_KEY = os.getenv('AWS_SECRET_ACCESS_KEY')
AWS_STORAGE_BUCKET_NAME = os.getenv('AWS_STORAGE_BUCKET_NAME')
AWS_S3_REGION_NAME = os.getenv('AWS_S3_REGION_NAME')
AWS_S3_CUSTOM_DOMAIN = f'{AWS_STORAGE_BUCKET_NAME}.s3.amazonaws.com'

AWS_S3_FILE_OVERWRITE = False
AWS_DEFAULT_ACL = None

FATURAS_URL = f'https://{AWS_S3_CUSTOM_DOMAIN}/faturas/'

ACCOUNT_LOGOUT_ON_GET = True

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sites',

    # Apps terceiros
    'rolepermissions',
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'channels',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'djoser',
    'ninja',
    'corsheaders',
    'import_export',
    'storages',

    # Meus apps
    'usuarios',  # App principal de compatibilidade
    'usuarios_api',  # Modelos base e API de usuários
    'administradores',  # Gestão de administradores
    'clientes',  # Gestão de clientes
    'geradores',  # Gestão de geradores
    'parceiros',  # Gestão de parceiros e comissões
    'unidades_consumidoras',  # Gestão de unidades consumidoras
    'distribuidoras',
    'faturas',
    'usinas',
    'dashboard',
    'relatorios',
    'extracao',
    'notificacoes',
    'pagamentos',
    'mcp',  # MCP - Model Context Protocol
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'allauth.account.middleware.AccountMiddleware',
    'core.middleware.RestrictSwaggerMiddleware',
    'core.admin_2fa_middleware.Admin2FAMiddleware',  # Middleware 2FA para admin
    'apps.mcp.middleware.MCPSecurityMiddleware',  # Middleware de segurança MCP
]

CORS_ALLOW_ALL_ORIGINS = False

CORS_ALLOWED_ORIGINS = [
    'http://localhost:8080', 
    'http://127.0.0.1:8000',
    'http://127.0.0.1:8080',  
    'http://localhost:3000',
    'http://127.0.0.1:3000',
    'https://painel.energee.com.br',
    'http://127.0.0.1:8100',  # Django (Gunicorn)
    'http://127.0.0.1:8102',  # Django (Daphne)
]

CORS_ALLOW_CREDENTIALS = True

CORS_ALLOW_HEADERS = [
    'Authorization',
    'Content-Type',
    'X-CSRFToken',
]

CORS_ALLOW_METHODS = [
    'GET',
    'POST',
    'OPTIONS',
    'PATCH',
    'DELETE',
    'PUT',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, 'templates')],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]     

DATA_UPLOAD_MAX_NUMBER_FIELDS = 15000 

WSGI_APPLICATION = 'core.wsgi.application'
ASGI_APPLICATION = 'core.asgi.application'

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {
            "hosts": [("redis_v2", 6379)], 
        },
    },
}

# Database (MySQL)
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': os.getenv('MYSQL_DATABASE'),
        'USER': os.getenv('MYSQL_USER'),
        'PASSWORD': os.getenv('MYSQL_PASSWORD'),
        'HOST': os.getenv('MYSQL_HOST'),
        'PORT': os.getenv('MYSQL_PORT'),
        'OPTIONS': {
            'init_command': "SET sql_mode='STRICT_TRANS_TABLES'",
        },
    }
}

AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
]

ACCOUNT_AUTHENTICATION_METHOD = 'email' 
ACCOUNT_EMAIL_REQUIRED = True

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

LANGUAGE_CODE = 'pt-BR'
TIME_ZONE = 'America/Sao_Paulo'
USE_I18N = True
USE_TZ = True

# Static files
STATIC_URL = '/static/'
STATICFILES_DIRS = (os.path.join(BASE_DIR, 'templates/static'),)
STATIC_ROOT = os.path.join(BASE_DIR, 'static_v2')  # Alterado para evitar conflitos
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')
MEDIA_URL = '/media/'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

AUTH_USER_MODEL = 'usuarios_api.Users'

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
}

DJOSER = {
    'USER_ID_FIELD': 'id',
    'LOGIN_FIELD': 'email',
    'USER_CREATE_PASSWORD_RETYPE': True,
    'PASSWORD_RESET_CONFIRM_URL': 'reset-password-confirm/{uid}/{token}',
    'SEND_ACTIVATION_EMAIL': False,
    'SERIALIZERS': {
        'user_create': 'usuarios.serializers.UserCreateSerializer',
        'user': 'usuarios.serializers.UserSerializer',
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=10), 
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    'BLACKLIST_AFTER_ROTATION': True,
    'ROTATE_REFRESH_TOKENS': True,
    'UPDATE_LAST_LOGIN': True,
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': SECRET_KEY,
    'VERIFYING_KEY': None,
    'AUTH_HEADER_TYPES': ('Bearer',),
    'AUTH_HEADER_NAME': 'HTTP_AUTHORIZATION',
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
}

NINJA_CSRF = True

ROLEPERMISSIONS_MODULE = 'core.roles'

MESSAGE_TAGS = {
    constants.DEBUG: 'alert-primary',
    constants.ERROR: 'alert-danger',
    constants.SUCCESS: 'alert-success',
    constants.INFO: 'alert-info',
    constants.WARNING: 'alert-warning'
}

EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = os.getenv('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'True').lower() == 'true'
EMAIL_HOST_USER = os.getenv('EMAIL_USER')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_PASSWORD')
DEFAULT_FROM_EMAIL = os.getenv('EMAIL_USER', 'painel.energee@gmail.com')  

LOGIN_REDIRECT_URL = '/'

# Configuração para URLs de redefinição de senha
DEFAULT_HOST = 'painel.energee.com.br'

# URLs do frontend para redefinição de senha
FRONTEND_DEV_URL = 'http://localhost:3000'
FRONTEND_PROD_URL = 'https://painel.energee.com.br'

# Configuração de logging
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {message}',
            'style': '{',
        },
        'simple': {
            'format': '{levelname} {message}',
            'style': '{',
        },
        'diagnostic': {
            'format': '[DIAGNOSTIC] {levelname} {asctime} {module}:{funcName}:{lineno} - {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'level': 'DEBUG',
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
        'file': {
            'level': 'DEBUG',
            'class': 'logging.FileHandler',
            'filename': os.path.join(BASE_DIR, 'debug.log'),
            'formatter': 'verbose',
            'mode': 'a',  # Modo de anexar (append) para não sobrescrever o arquivo
        },
        'diagnostic_file': {
            'level': 'DEBUG',
            'class': 'logging.StreamHandler',  # Alterado para StreamHandler para evitar problemas de permissão
            'formatter': 'diagnostic',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['console', 'file'],
            'level': 'INFO',
            'propagate': True,
        },
        'usuarios': {
            'handlers': ['console', 'file', 'diagnostic_file'],
            'level': 'DEBUG',  # Garantir que os logs de DEBUG sejam capturados
            'propagate': True,
        },
        'notificacoes': {
            'handlers': ['console', 'file'],
            'level': 'DEBUG',
            'propagate': True,
        },
        'extracao': {
            'handlers': ['console', 'file'],
            'level': 'DEBUG',
            'propagate': True,
        },
        'diagnostic': {
            'handlers': ['console', 'diagnostic_file'],
            'level': 'DEBUG',
            'propagate': False,
        },
        'security': {
            'handlers': ['console', 'file'],
            'level': 'INFO',
            'propagate': False,
        },
    },
    'root': {
        'handlers': ['console', 'file'],
        'level': 'DEBUG',  # Aumentando o nível de log para DEBUG
    },
}

# ===============================
# Configurações do ZapSign
# ===============================
ZAPSIGN_API_URL = os.getenv('ZAPSIGN_API_URL', 'https://api.zapsign.com.br/api/v1')
ZAPSIGN_API_TOKEN = os.getenv('ZAPSIGN_API_TOKEN', '')

# Se não houver token nas variáveis de ambiente, use o token padrão (produção)
if not ZAPSIGN_API_TOKEN:
    ZAPSIGN_API_TOKEN = "41d7076e-d93e-4289-987c-05d5dabc5b812e837fce-0773-4c3a-b5ca-546d641254a9"
    ZAPSIGN_API_URL = "https://api.zapsign.com.br/api/v1"  # API oficial de produção

# ===============================
# Configuração do Webhook ZapSign
# ===============================

# URL do webhook para receber eventos do ZapSign
# IMPORTANTE: Esta URL deve estar acessível publicamente pela internet
if DEBUG:
    # Em desenvolvimento - Use ngrok ou túnel similar
    ZAPSIGN_WEBHOOK_URL = 'https://00b2-201-150-148-225.ngrok-free.app/api/v1/usuarios/webhook/zapsign/'
else:
    # Em produção - Use seu domínio real
    ZAPSIGN_WEBHOOK_URL = 'https://painel.energee.com.br/api/v1/usuarios/webhook/zapsign/'

# URL alternativa do webhook via variável de ambiente (tem prioridade)
ZAPSIGN_WEBHOOK_URL = os.getenv('ZAPSIGN_WEBHOOK_URL', ZAPSIGN_WEBHOOK_URL)

# =============================================================================
# MCP (Model Context Protocol) Settings
# =============================================================================
MCP_SETTINGS = {
    'RATE_LIMIT_PER_MINUTE': int(os.getenv('MCP_RATE_LIMIT_MINUTE', 60)),
    'RATE_LIMIT_PER_HOUR': int(os.getenv('MCP_RATE_LIMIT_HOUR', 1000)), 
    'BURST_LIMIT': int(os.getenv('MCP_BURST_LIMIT', 10)),
    'AUDIT_LOG_ENABLED': True,
    'ADMIN_ONLY_ACCESS': True,  # Somente administradores podem acessar
    'ALLOWED_ROLES': ['AD'],  # Apenas role 'AD' (Administrador)
}
