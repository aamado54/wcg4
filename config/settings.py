# File: config/settings.py

from pathlib import Path
import os
import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# Si DEBUG no está en el entorno:
# - Local (sin Railway) → True
# - Railway / con RAILWAY_* → False (producción segura por defecto)
_raw_debug = os.environ.get("DEBUG")
if _raw_debug is None:
    _on_railway = bool(
        os.environ.get("RAILWAY_ENVIRONMENT")
        or os.environ.get("RAILWAY_PROJECT_ID")
        or os.environ.get("RAILWAY_STATIC_URL")
    )
    DEBUG = not _on_railway
else:
    DEBUG = _raw_debug.lower() == "true"

_secret = os.environ.get("SECRET_KEY")
if _secret:
    SECRET_KEY = _secret
elif DEBUG:
    SECRET_KEY = "unsafe-dev-key"
else:
    raise ImproperlyConfigured(
        "SECRET_KEY must be set via environment when DEBUG is False."
    )

FORMAT_MODULE_PATH = ["config.formats"]

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get(
        "ALLOWED_HOSTS",
        "127.0.0.1,localhost"
    ).split(",")
    if host.strip()
]

# Railway health checker usa Host: healthcheck.railway.app (evita 400 y timeouts de deploy).
if (
    os.environ.get("RAILWAY_ENVIRONMENT")
    or os.environ.get("RAILWAY_PROJECT_ID")
) and "healthcheck.railway.app" not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append("healthcheck.railway.app")

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "CSRF_TRUSTED_ORIGINS",
        "http://127.0.0.1,http://localhost"
    ).split(",")
    if origin.strip()
]

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # PGC1 / operativo
    'core',
    'accounts.apps.AccountsConfig',
    'imports',
    'pgc',
    'feedback',
    'portal',
    'crm',
    'risk',
    'pgo',
    'reports',
    'gerencia',

    # WCG One (coexistencia de modelos / módulos)
    'apps.portal.apps.PortalConfig',
    'apps.core.apps.CoreConfig',
    'apps.crm.apps.CrmConfig',
    'apps.risk.apps.RiskConfig',
    'apps.pgo.apps.PgoConfig',
    'apps.pgc.apps.PgcConfig',
    'apps.legacy_pgc1.apps.LegacyPgc1Config',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'pgc.middleware.PgcAutoRecalcMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.access.wcg_access',
                'core.ops_hub.ops_hub_context',
                'core.wcg_nav.wcg_nav_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

DATABASE_URL = os.environ.get('DATABASE_URL')

if DATABASE_URL:
    DATABASES = {
        'default': dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=600,
            ssl_require=True
        )
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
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

LANGUAGE_CODE = 'es-gt'
TIME_ZONE = 'America/Guatemala'
USE_I18N = True
USE_TZ = True
# Formato numérico WCG: coma miles, punto decimal (ver config.formats.es_gt).
USE_THOUSAND_SEPARATOR = True
NUMBER_GROUPING = 3

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

UPLOADS_ROOT = BASE_DIR / 'uploads'
OUTPUT_ROOT = BASE_DIR / 'output'

# Plantilla de evaluación financiera (Z Altman / Carátula) — extensión Balón.
# Sustituible por env o por upload futuro vía load_evaluacion(uploaded_file=...).
WCG_EVALUACION_RIESGO_XLSX = Path(
    os.environ.get(
        "WCG_EVALUACION_RIESGO_XLSX",
        str(BASE_DIR / "docs" / "WCG-evaluacion-riesgo-clientes-2025.xlsx"),
    )
)
# Directorio de plantillas individuales por cliente (Task 3B).
WCG_EVALUACION_PLANTILLAS_DIR = Path(
    os.environ.get(
        "WCG_EVALUACION_PLANTILLAS_DIR",
        str(BASE_DIR.parent / "data" / "now" / "plantillas" / "ejemplos"),
    )
)
# Plantillas subidas vía UI (persisten en MEDIA_ROOT / volumen Railway).
WCG_EVALUACION_UPLOAD_DIR = Path(
    os.environ.get(
        "WCG_EVALUACION_UPLOAD_DIR",
        str(MEDIA_ROOT / "evaluacion" / "plantillas"),
    )
)

WCG_STRESS_REPORTES_DIR = Path(
    os.environ.get(
        "WCG_STRESS_REPORTES_DIR",
        str(BASE_DIR.parent / "data" / "now" / "reportes"),
    )
)

LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/panel/'
LOGOUT_REDIRECT_URL = '/accounts/login/'

# Allowlist extra Balón/Gerencia (legacy + bootstrap). También acceden usuarios con
# Perfil → rol Gerencia o Administrador en /admin/ (accounts.UserProfile).
# Override env: WCG_RISK_GERENCIA_USERNAMES=caa,gsoler
WCG_RISK_GERENCIA_USERNAMES = [
    u.strip()
    for u in os.environ.get("WCG_RISK_GERENCIA_USERNAMES", "caa,gsoler").split(",")
    if u.strip()
]
# Único(s) superusuario(s) tras apply_access_policy.
WCG_SUPERUSER_USERNAMES = [
    u.strip()
    for u in os.environ.get("WCG_SUPERUSER_USERNAMES", "caa").split(",")
    if u.strip()
]

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Capturas manuales PGO (horario America/Guatemala, append-only).
PGO_CAPTURAS_TIMEZONE = TIME_ZONE
PGO_CAPTURAS_BUSINESS_HOURS = (9, 18)  # hora local [inicio, fin); configurable
PGO_CAPTURAS_OPERATION_ID_MIN = 5
PGO_CAPTURAS_OPERATION_ID_MAX = 20
PGO_CAPTURAS_LEGAL_GARANTIAS_USERNAMES = ("Erick", "Celeste")
PGO_CAPTURAS_LEGAL_GARANTIAS_GROUP = ""  # opcional: nombre de grupo Django

# Inversiones PGC 2026: meses que incluyen Δ bancario en captaciones (1–8); desde 9 solo AP+PG (+ puente sep si aplica).
INVESTMENT_BANKS_UNTIL_MONTH_2026 = int(
    os.environ.get("INVESTMENT_BANKS_UNTIL_MONTH", "8")
)

# TV PGC: regeneración matplotlib en servidor (manage.py / admin). Sin esta variable,
# solo importan export Plotly «4 charts» o activar archivo archivado.
PGC_TV_CHARTS_UNLOCK_SECRET = os.environ.get("PGC_TV_CHARTS_UNLOCK_SECRET", "").strip()