"""Configuración del servicio de publicación.

Todo se define con variables de entorno `GEOPORTAL_*`; no hay secretos en el código. En producción
(`GEOPORTAL_DEBUG` apagado) faltar la clave secreta o los hosts permitidos detiene el arranque.
"""
import os
from pathlib import Path
from urllib.parse import urlparse, unquote

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env(nombre, defecto=None):
    return os.environ.get(f'GEOPORTAL_{nombre}', defecto)


def env_bool(nombre, defecto=False):
    valor = env(nombre)
    return defecto if valor is None else valor.strip().lower() in ('1', 'true', 'si', 'sí', 'yes')


def env_lista(nombre, defecto=()):
    valor = env(nombre)
    return list(defecto) if valor is None else [x.strip() for x in valor.split(',') if x.strip()]


def env_int(nombre, defecto):
    try:
        return int(env(nombre, defecto))
    except (TypeError, ValueError):
        raise ImproperlyConfigured(f'GEOPORTAL_{nombre} debe ser un número entero.')


DEBUG = env_bool('DEBUG', False)

SECRET_KEY = env('SECRET_KEY')
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured('Define GEOPORTAL_SECRET_KEY (una cadena larga y aleatoria) antes de arrancar.')
    SECRET_KEY = 'clave-insegura-solo-para-desarrollo-local'

ALLOWED_HOSTS = env_lista('ALLOWED_HOSTS', ['127.0.0.1', 'localhost'] if DEBUG else [])
if not ALLOWED_HOSTS:
    raise ImproperlyConfigured('Define GEOPORTAL_ALLOWED_HOSTS (dominios separados por comas).')

# Detrás de nginx: confiar en X-Forwarded-For y X-Forwarded-Proto solo si el proxy es de confianza.
CONFIAR_EN_PROXY = env_bool('TRUST_PROXY', False)
if CONFIAR_EN_PROXY:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Carpeta de datos del servicio: base SQLite (solo desarrollo) y fotografías. Nunca la sirve nginx.
DATA_DIR = Path(env('DATA_DIR', BASE_DIR / 'datos'))

INSTALLED_APPS = [
    'django.contrib.auth',
    'django.contrib.gis',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'rest_framework',
    'nucleo',
    'cuentas',
    'puntos',
    'cargas',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'nucleo.middleware.CabeceraAjaxMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'cuentas.middleware.SesionAcotadaMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'nucleo.middleware.CabecerasRespuestaMiddleware',
]
X_FRAME_OPTIONS = 'DENY'

# HTTPS y HSTS los aplica nginx (deploy/nginx-seguridad.conf); repetirlos aquí duplicaría las cabeceras.
SILENCED_SYSTEM_CHECKS = ['security.W004', 'security.W008']

ROOT_URLCONF = 'config.urls'
WSGI_APPLICATION = 'config.wsgi.application'
APPEND_SLASH = False


def _base_de_datos():
    """PostGIS en producción y en la integración continua; SpatiaLite solo para desarrollo local.

    Las geometrías (por ejemplo, la ubicación de un punto) se guardan como columnas espaciales con SRID 4326, así que
    ambos motores necesitan su extensión geográfica: PostGIS en PostgreSQL y mod_spatialite en SQLite.
    """
    url = env('DATABASE_URL')
    if not url:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        return {'ENGINE': 'django.contrib.gis.db.backends.spatialite', 'NAME': DATA_DIR / 'db.sqlite3'}
    u = urlparse(url)
    motores = {
        'postgres': 'django.contrib.gis.db.backends.postgis', 'postgresql': 'django.contrib.gis.db.backends.postgis',
        'postgis': 'django.contrib.gis.db.backends.postgis', 'sqlite': 'django.contrib.gis.db.backends.spatialite',
        'spatialite': 'django.contrib.gis.db.backends.spatialite',
    }
    if u.scheme not in motores:
        raise ImproperlyConfigured('GEOPORTAL_DATABASE_URL debe empezar con postgresql:// (PostGIS) o sqlite:/// (SpatiaLite).')
    if motores[u.scheme].endswith('spatialite'):
        return {'ENGINE': motores[u.scheme], 'NAME': unquote(u.path[1:]) or DATA_DIR / 'db.sqlite3'}
    return {
        'ENGINE': motores[u.scheme], 'NAME': unquote(u.path[1:]), 'USER': unquote(u.username or ''),
        'PASSWORD': unquote(u.password or ''), 'HOST': u.hostname or '', 'PORT': str(u.port or ''),
        'CONN_MAX_AGE': 60,
    }


DATABASES = {'default': _base_de_datos()}

# Bibliotecas geográficas (GDAL y GEOS). En Linux se encuentran solas; en Windows o en instalaciones fuera de lo
# habitual se indica la ruta de cada biblioteca compartida.
if env('GDAL_LIBRARY_PATH'):
    GDAL_LIBRARY_PATH = env('GDAL_LIBRARY_PATH')
if env('GEOS_LIBRARY_PATH'):
    GEOS_LIBRARY_PATH = env('GEOS_LIBRARY_PATH')
if env('SPATIALITE_LIBRARY_PATH'):
    SPATIALITE_LIBRARY_PATH = env('SPATIALITE_LIBRARY_PATH')
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

AUTHENTICATION_BACKENDS = ['cuentas.backends.UsuarioOCorreo']

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 12}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ---------------- sesiones y cookies ----------------
# Duración máxima de la sesión y cierre por inactividad (la interfaz refleja estos valores).
SESION_MAXIMA_HORAS = env_int('SESSION_MAX_HOURS', 8)
INACTIVIDAD_MINUTOS = env_int('IDLE_MINUTES', 30)
SESSION_COOKIE_AGE = INACTIVIDAD_MINUTOS * 60
SESSION_SAVE_EVERY_REQUEST = True          # cada petición renueva la ventana de inactividad
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Strict'
CSRF_COOKIE_HTTPONLY = False                # la interfaz lee la cookie para enviar X-CSRFToken
CSRF_COOKIE_SAMESITE = 'Lax'
CSRF_TRUSTED_ORIGINS = env_lista('CSRF_TRUSTED_ORIGINS')
CSRF_FAILURE_VIEW = 'nucleo.http.csrf_fallo'

COOKIES_SEGURAS = env_bool('SECURE_COOKIES', not DEBUG)
if COOKIES_SEGURAS:
    # El prefijo __Host- obliga a Secure, ruta «/» y ningún dominio; la interfaz ya lo espera.
    SESSION_COOKIE_NAME = '__Host-sessionid'
    CSRF_COOKIE_NAME = '__Host-csrftoken'
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# ---------------- Django REST Framework ----------------
# Solo JSON (sin la interfaz navegable), sesión con CSRF y errores con la forma `{ "detalle": ... }`.
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': ['rest_framework.authentication.SessionAuthentication'],
    'DEFAULT_PERMISSION_CLASSES': ['nucleo.drf.ConSesion'],
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
    'DEFAULT_PARSER_CLASSES': ['rest_framework.parsers.JSONParser', 'rest_framework.parsers.MultiPartParser'],
    'EXCEPTION_HANDLER': 'nucleo.drf.manejar_error',
    'UNAUTHENTICATED_USER': 'django.contrib.auth.models.AnonymousUser',
}

# ---------------- límites ----------------
DATA_UPLOAD_MAX_MEMORY_SIZE = env_int('MAX_BODY_MB', 40) * 1024 * 1024   # un lote con fotografías cabe aquí
FOTO_MAX_BYTES = 2 * 1024 * 1024
FOTO_MAX_PIXELES = 40_000_000
PUNTOS_MAX_POR_LOTE = 2000
INTENTOS_MAX = 5                 # accesos fallidos antes de bloquear
INTENTOS_VENTANA_MIN = 15        # minutos que dura el bloqueo
INTENTOS_MAX_POR_IP = 30

# ---------------- cargas de capas (fase D) ----------------
# Los archivos llegan a una cuarentena privada dentro de la carpeta de datos (nunca la sirve nginx), se pasan por ClamAV
# y se leen con GDAL/OGR en el worker. nginx admite hasta 410 MB por petición (deploy/nginx-seguridad.conf).
CARGA_MAX_MB = env_int('UPLOAD_MAX_MB', 400)                # todos los archivos de una carga
CARGA_ARCHIVO_MAX_MB = env_int('UPLOAD_FILE_MAX_MB', 200)  # cada archivo
CARGA_MAX_ARCHIVOS = 20
CARGA_MAX_ENTIDADES = env_int('UPLOAD_MAX_FEATURES', 500_000)
ZIP_MAX_ENTRADAS = 300
ZIP_MAX_DESCOMPRIMIDO_MB = env_int('ZIP_MAX_UNCOMPRESSED_MB', 1024)
ZIP_MAX_PROPORCION = 100                                    # descomprimido / comprimido: más es una bomba ZIP
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024               # lo mayor va a un archivo temporal, no a memoria
FILE_UPLOAD_PERMISSIONS = 0o600
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o700

# Antivirus: clamd por TCP (en el mismo servidor). Sin GEOPORTAL_CLAMAV_HOST las cargas no se escanean, la revisión
# lo indica y `check --deploy` lo avisa.
CLAMAV_HOST = env('CLAMAV_HOST')
CLAMAV_PORT = env_int('CLAMAV_PORT', 3310)
CLAMAV_TIMEOUT_S = env_int('CLAMAV_TIMEOUT_S', 120)

# ---------------- tareas en segundo plano (Celery + Redis) ----------------
# Fase D: la validación y conversión de cargas se harán en un proceso aparte (worker) que recibe las tareas por Redis.
# Sin GEOPORTAL_REDIS_URL las tareas corren en el mismo proceso que la petición (solo sirve para desarrollo y pruebas;
# `check --deploy` lo avisa).
REDIS_URL = env('REDIS_URL')
if REDIS_URL and not REDIS_URL.startswith(('redis://', 'rediss://')):
    raise ImproperlyConfigured('GEOPORTAL_REDIS_URL debe empezar con redis:// o rediss://.')
CELERY_BROKER_URL = REDIS_URL or 'memory://'
CELERY_TASK_ALWAYS_EAGER = not REDIS_URL
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TASK_IGNORE_RESULT = True               # el estado de cada carga vivirá en PostgreSQL, no en Redis
CELERY_ACCEPT_CONTENT = ['json']               # nunca pickle: un mensaje no puede ejecutar código al leerse
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TASK_ACKS_LATE = True                   # si el worker cae a mitad de una tarea, se vuelve a entregar
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1          # las tareas serán largas: una a la vez por proceso
CELERY_TASK_SOFT_TIME_LIMIT = env_int('TASK_SOFT_LIMIT_S', 600)
CELERY_TASK_TIME_LIMIT = CELERY_TASK_SOFT_TIME_LIMIT + 60
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_BROKER_TRANSPORT_OPTIONS = {'visibility_timeout': CELERY_TASK_TIME_LIMIT * 2}
CELERY_TIMEZONE = 'America/Merida'

# Cuenta de demostración: solo existe con DEBUG y si se definen estas variables. Nunca en producción.
CUENTA_DEMO = None
if DEBUG and env('DEMO_USUARIO') and env('DEMO_CONTRASENA'):
    CUENTA_DEMO = {'usuario': env('DEMO_USUARIO'), 'contrasena': env('DEMO_CONTRASENA')}

LANGUAGE_CODE = 'es-mx'
TIME_ZONE = 'America/Merida'
USE_TZ = True
USE_I18N = True

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {'simple': {'format': '%(asctime)s %(levelname)s %(name)s: %(message)s'}},
    'handlers': {'consola': {'class': 'logging.StreamHandler', 'formatter': 'simple'}},
    'root': {'handlers': ['consola'], 'level': env('LOG_LEVEL', 'INFO')},
}
