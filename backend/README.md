# Servicio de publicación de DeltaMap-CEDESU

API en Django que respalda la interfaz de `web/`. Las fases 0 a 2 son del plan original; C, D y E, del documento de arquitectura:

| Fase | Qué incluye | Estado |
|---|---|---|
| 0 · Fundación | Proyecto Django, configuración por variables de entorno, salud, CI con PostgreSQL | Hecha |
| 1 · Sesiones y roles | Entrar y salir, roles `admin` e `investigador`, bloqueo por intentos, bitácora | Hecha |
| 2 · Puntos de campo | Alta, edición y baja de puntos, importación por lote, fotografías | Hecha |
| C · GeoDjango y PostGIS (documento de arquitectura) | La ubicación del punto es una geometría `Point` SRID 4326 con índice espacial; la API sigue enviando `lat` y `lon` | Hecha |
| D · Cargas y procesamiento | Redis y Celery; recepción en cuarentena con Django REST Framework, ClamAV, verificación del contenido, lectura y conversión a WGS 84 con GDAL/OGR, entidades en PostGIS, reporte por capa y vista previa | Hecha |
| E · Revisión y publicación | Cambios de estado solo por la administración, publicación atómica que archiva la versión anterior, eliminación de archivadas, `/capas` con filtro por acceso, geometría completa y simbología guardada | Hecha |
| F y G | Teselas MVT con Martin, despliegue y aceptación | Pendientes |

## Requisitos

- Python 3.12 o superior.
- PostgreSQL 14 o superior con **PostGIS 3** en producción. La migración ejecuta `CREATE EXTENSION postgis` si hace
  falta, así que la cuenta de la base necesita permiso para crearla (o la extensión ya creada por quien administra).
- **GDAL 3.9 o superior y GEOS** (bibliotecas del sistema que usa GeoDjango). Con versiones anteriores Django avisa
  (`gis.W001`) que no puede bloquear referencias espaciales maliciosas y el chequeo de despliegue falla. Debian 13
  (trixie) trae GDAL 3.10 con `apt install gdal-bin`; Ubuntu 24.04 trae 3.8 y necesita un paquete más reciente. En Windows,
  con [OSGeo4W](https://trac.osgeo.org/osgeo4w/) o conda-forge, y se indican las rutas con `GEOPORTAL_GDAL_LIBRARY_PATH`
  y `GEOPORTAL_GEOS_LIBRARY_PATH`.
- En desarrollo, sin `GEOPORTAL_DATABASE_URL`, se usa SQLite con **SpatiaLite** (`mod_spatialite`). Lo más sencillo es
  usar Docker (ver la sección siguiente).

## Puesta en marcha con Docker (recomendada)

Con Docker Desktop no hace falta instalar GDAL, GEOS, PostgreSQL, Redis ni ClamAV en el equipo. Desde `backend/`:

```bash
docker compose up -d
```

Levanta PostGIS 16 (en `127.0.0.1:5433`), Redis y ClamAV (sin puerto publicado), un worker de Celery y el servicio en
`http://127.0.0.1:8000`, con el código montado para que los
cambios se vean al momento. Migrar, crear una cuenta y correr las pruebas:

```bash
docker compose run --rm api python manage.py migrate
```

```bash
docker compose run --rm api python manage.py crear_usuario maria --rol admin --nombre "María López"
```

Con `--generar` el comando crea una contraseña aleatoria fuerte (20 caracteres, unos 113 bits) y la muestra una sola
vez; con `--salida cuenta-servidor.txt` la escribe en ese archivo (permisos `0600`, nunca sobrescribe; git ignora
`cuenta-*.txt`) en vez de mostrarla. Guárdala en un gestor de contraseñas y borra el archivo:

```bash
docker compose run --rm api python manage.py crear_usuario admin.deltamap --rol admin --nombre "Administración DeltaMap-CEDESU" --cargo "Administración del visualizador cartográfico" --generar --salida cuenta-servidor.txt
```

```bash
docker compose run --rm api python manage.py test
```

La primera vez ClamAV descarga sus firmas (unos minutos, ~300 MB); mientras tanto el worker reintenta las cargas. La
cuarentena y las fotografías van a un volumen de Docker (`datos`), no al disco de Windows, para que el antivirus del
equipo no bloquee los archivos antes que ClamAV.

Para comprobar que el worker recibe tareas por Redis (responde `pong` en `docker compose logs worker`):

```bash
docker compose exec worker celery -A config call nucleo.ping
```

Es el mismo entorno que la integración continua (PostGIS 3.4 y GDAL 3.10 de Debian trixie). Solo es para desarrollo: la contraseña
de la base es fija y `DEBUG` está activo.

## Puesta en marcha (desarrollo, sin Docker)

Antes hay que tener en el equipo las bibliotecas geográficas, que `pip` no instala:

- **GDAL 3.9 o superior y GEOS.** En Debian 13 (trixie): `apt install gdal-bin`. En Windows, con
  [OSGeo4W](https://trac.osgeo.org/osgeo4w/) o conda-forge, y se indican las rutas con `GEOPORTAL_GDAL_LIBRARY_PATH`
  y `GEOPORTAL_GEOS_LIBRARY_PATH` (por ejemplo `C:/OSGeo4W/bin/gdal310.dll` y `C:/OSGeo4W/bin/geos_c.dll`).
- **Una base espacial**, una de dos:
  - SpatiaLite (lo que se usa sin `GEOPORTAL_DATABASE_URL`): `apt install libsqlite3-mod-spatialite`; en Windows viene
    con OSGeo4W y se indica con `GEOPORTAL_SPATIALITE_LIBRARY_PATH` (`C:/OSGeo4W/bin/mod_spatialite.dll`).
  - PostGIS: definir `GEOPORTAL_DATABASE_URL=postgresql://...` e instalar `requirements-prod.txt` (trae psycopg).

Sin estas bibliotecas Django se detiene con «Could not find the GDAL library». Si no quieres instalarlas, usa Docker
(sección anterior).

Desde `backend/`:

```bash
python -m venv .venv
```

```bash
.venv/Scripts/pip install -r requirements.txt
```

En Linux o macOS la ruta es `.venv/bin/pip` (y `.venv/bin/python` en los comandos siguientes).

```bash
GEOPORTAL_DEBUG=1 .venv/Scripts/python manage.py migrate
```

```bash
GEOPORTAL_DEBUG=1 .venv/Scripts/python manage.py crear_usuario maria --rol admin --nombre "María López" --cargo "Coordinación"
```

La contraseña se pide por teclado (dos veces) y debe tener al menos 12 caracteres, o se genera con `--generar`. Nunca se pasa como argumento.

```bash
GEOPORTAL_DEBUG=1 .venv/Scripts/python manage.py runserver 127.0.0.1:8000
```

Para usar la interfaz contra este servicio, desde `web/`:

```bash
GEOPORTAL_API=http://127.0.0.1:8000 npm run dev
```

Y compilar la interfaz con la API activada:

```bash
VITE_API_BASE=/api npm run build
```

En Git Bash para Windows antepón `MSYS_NO_PATHCONV=1` a ese último comando: si no, Git Bash convierte `/api` en una ruta de disco.

## Pruebas

```bash
.venv/Scripts/python manage.py test
```

Son 142 pruebas. Cubren:

| Área | Qué se prueba |
|---|---|
| Núcleo | Salud, errores en JSON, cabecera `X-Requested-With`, CSRF, bitácora que no se edita ni se borra, arranque que exige clave y hosts. |
| Sesiones | Entrar con usuario o correo, mismo mensaje para usuario inexistente y contraseña errónea, cuentas sin perfil o inactivas, cambio de clave de sesión al entrar, cookie `HttpOnly`, caducidad absoluta, salida. |
| Bloqueo | Cinco fallos bloquean la cuenta aunque luego la contraseña sea correcta; no afecta a otras cuentas; cuenta igual con usuario o correo; termina con el tiempo; bloqueo por dirección. |
| Cuentas | Comando `crear_usuario`: rol, contraseña débil, usuario o correo repetidos, contraseña generada (formato y archivo `0600` que nunca se sobrescribe). |
| Puntos | Acceso solo con sesión, ids del servidor, valores por omisión, validación de coordenadas, altitud, fecha, hora y textos, edición parcial, permisos por autor o administración, lote de todo o nada. |
| Tareas | La tarea de prueba se ejecuta; solo JSON (nunca pickle); sin Redis corren en el proceso y con Redis van al worker; Redis responde; el chequeo de despliegue avisa sin Redis; una URL de Redis inválida impide arrancar. |
| Cargas: recepción | Sesión y cabecera, errores en JSON, respuesta del contrato, cuarentena con permisos `0700`/`0600`, ficha incompleta o con valores fuera de lista, nombres peligrosos (rutas, doble extensión, caracteres de dirección), combinaciones de archivos, huella SHA-256, límite de tamaño, versiones y capa nueva, quién ve cada carga, totales, filtro y vista previa. |
| Cargas: formatos | GeoJSON, Shapefile en UTM (con `.prj`, con sistema declarado y sin ninguno), ZIP con Shapefile, KML, GPX, CSV con columnas UTM (fórmulas neutralizadas), GeoPackage, Excel y GeoTIFF; geometría inválida reparada; coordenadas imposibles. |
| Cargas: rechazos | ZIP con rutas `../`, programas, ZIP anidados y bombas; KML con DOCTYPE (XXE) o raíz falsa; contenido que no corresponde a la extensión (programas, HTML, GeoPackage falso, JSON roto). |
| Cargas: publicación | Solo la administración cambia estados; transiciones no permitidas (409), nota obligatoria al devolver o archivar, sin entidades no se aprueba; publicar archiva la versión anterior y la base impide dos publicadas; capa nueva con el mismo nombre; `/capas` y la geometría completa filtradas por acceso; retirar y reabrir; eliminar solo archivadas (borra entidades y archivos, la bitácora queda); simbología solo de la administración y con límite de tamaño. |
| Antivirus | Archivo con la firma de prueba EICAR (se borra de la cuarentena), sin ClamAV configurado, ClamAV caído, el cliente habla con clamd, aviso de despliegue sin ClamAV y, con el ClamAV de Compose, detección real de EICAR. |
| Fotografías | PNG, JPEG y WebP; tipo declarado contra contenido; SVG, HTML, GIF y enlaces externos rechazados; límite de 2 MB y de resolución; metadatos EXIF eliminados; conservar, quitar y reemplazar; borrado del archivo. |

La integración continua corre las mismas pruebas contra PostgreSQL 16 con PostGIS 3.4 y Redis 7.4, y comprueba que no falten migraciones.
Ahí el antivirus se prueba con un clamd falso que habla el mismo protocolo; la prueba con ClamAV real corre en Compose.
Las pruebas de geometría cubren el guardado como punto WGS 84, la edición parcial de coordenadas, una consulta espacial
(`ubicacion__within`) y la migración de `lat`/`lon` a geometría en ida y vuelta.

## Configuración

Todo se define con variables de entorno. Hay una plantilla en [.env.example](.env.example).

| Variable | Descripción | Por omisión |
|---|---|---|
| `GEOPORTAL_SECRET_KEY` | Clave secreta de Django. **Obligatoria** sin `DEBUG`. | Ninguna |
| `GEOPORTAL_ALLOWED_HOSTS` | Dominios permitidos, separados por comas. **Obligatoria** sin `DEBUG`. | `127.0.0.1,localhost` con `DEBUG` |
| `GEOPORTAL_DEBUG` | Modo de desarrollo. Nunca en producción. | `0` |
| `GEOPORTAL_DATABASE_URL` | `postgresql://usuario:clave@host:puerto/base` (PostGIS) o `sqlite:///ruta` (SpatiaLite). | SpatiaLite en la carpeta de datos |
| `GEOPORTAL_GDAL_LIBRARY_PATH`, `GEOPORTAL_GEOS_LIBRARY_PATH`, `GEOPORTAL_SPATIALITE_LIBRARY_PATH` | Ruta de cada biblioteca geográfica si no se encuentra sola (habitual en Windows). | Búsqueda automática |
| `GEOPORTAL_DATA_DIR` | Carpeta de datos: fotografías y, sin PostgreSQL, la base. nginx no debe servirla. | `backend/datos` |
| `GEOPORTAL_TRUST_PROXY` | Detrás de nginx: confía en `X-Forwarded-For` y `X-Forwarded-Proto`. | `0` |
| `GEOPORTAL_CSRF_TRUSTED_ORIGINS` | Orígenes de confianza para CSRF, por ejemplo `https://geoportal.ejemplo.mx`. | Ninguno |
| `GEOPORTAL_SECURE_COOKIES` | Cookies `Secure` con prefijo `__Host-`. | `1` sin `DEBUG` |
| `GEOPORTAL_SESSION_MAX_HOURS` | Duración máxima de una sesión. | `8` |
| `GEOPORTAL_IDLE_MINUTES` | Cierre por inactividad. | `30` |
| `GEOPORTAL_MAX_BODY_MB` | Tamaño máximo de un cuerpo JSON (un lote con fotos). | `40` |
| `GEOPORTAL_REDIS_URL` | Cola de tareas en segundo plano: `redis://host:6379/0` (o `rediss://` con TLS). Sin ella las tareas corren dentro de la petición y `check --deploy` avisa (`nucleo.W001`). | Ninguna |
| `GEOPORTAL_TASK_SOFT_LIMIT_S` | Segundos que puede durar una tarea antes de pedirle que se detenga; un minuto después se corta. | `600` |
| `GEOPORTAL_CLAMAV_HOST`, `GEOPORTAL_CLAMAV_PORT` | clamd (ClamAV) por TCP para escanear las cargas. Sin él no se escanean y `check --deploy` avisa (`nucleo.W002`). | Ninguno · `3310` |
| `GEOPORTAL_CLAMAV_TIMEOUT_S` | Segundos de espera de ClamAV por archivo. | `120` |
| `GEOPORTAL_UPLOAD_MAX_MB`, `GEOPORTAL_UPLOAD_FILE_MAX_MB` | Tamaño máximo de una carga y de cada archivo. nginx admite 410 MB por petición. | `400` · `200` |
| `GEOPORTAL_UPLOAD_MAX_FEATURES` | Entidades máximas por capa. | `500000` |
| `GEOPORTAL_ZIP_MAX_UNCOMPRESSED_MB` | Tamaño máximo de un ZIP descomprimido (además, proporción máxima 100:1). | `1024` |
| `GEOPORTAL_LOG_LEVEL` | Nivel de registro. | `INFO` |
| `GEOPORTAL_DEMO_USUARIO`, `GEOPORTAL_DEMO_CONTRASENA` | Cuenta que `GET /api/demo` muestra en el diálogo de acceso. Solo con `DEBUG`. | Ninguna |

## API implementada

Todas las rutas cuelgan de `/api/`. Los errores responden `{ "detalle": "..." }`. Las peticiones que modifican datos
exigen el token CSRF (cookie `csrftoken`, que deja `GET /api/sesion`) en `X-CSRFToken` y la cabecera
`X-Requested-With: GeoportalCEDESU`.

| Método | Ruta | Quién | Descripción |
|---|---|---|---|
| GET | `/salud` | Cualquiera | `{ "estado": "ok" }` si el servicio y la base responden; 503 si no. |
| GET | `/sesion` | Cualquiera | Persona con sesión o `{ "usuario": null }`. Deja la cookie CSRF. |
| POST | `/sesion` | Cualquiera | Entra con `{ usuario, contrasena }` (usuario o correo). 401 si falla, 429 si está bloqueado. |
| DELETE | `/sesion` | Con sesión | Sale. 204. |
| GET | `/demo` | Cualquiera | Cuenta de demostración; 404 salvo en desarrollo configurado. |
| GET | `/puntos` | Con sesión | Todos los puntos del equipo: `{ "puntos": [...] }`. |
| POST | `/puntos` | Con sesión | Crea un punto. 201 con el punto. |
| GET | `/puntos/<id>` | Con sesión | Un punto. |
| PUT | `/puntos/<id>` | Autor o `admin` | Edita lo que se mande; lo demás se conserva. |
| DELETE | `/puntos/<id>` | Autor o `admin` | Borra el punto y su fotografía. 204. |
| POST | `/puntos/lote` | Con sesión | `{ "puntos": [...] }`, hasta 2 000. Todo o nada; la fotografía no válida se descarta y se cuenta en `fotosDescartadas`. |
| GET | `/puntos/<id>/foto` | Con sesión | La fotografía, con `Content-Security-Policy: sandbox`. |
| POST | `/cargas/` | Con sesión | Multipart: `archivos`, `capa`, `estudio` (JSON) y, opcionales, `clave`, `modo` (`actualizar` o `nueva`), `sha256`, `crs`, `mapeo`. 201 con `{ id, estado: "recibida", estadoTexto, revision, layerKey, version }`; la revisión automática sigue en el worker. 422 con `campos`; 413 por tamaño. |
| GET | `/cargas?estado=` | Con sesión | `{ cargas: [...], totales: { estado: n } }`. La administración ve todas; quien investiga, solo las suyas. |
| GET | `/cargas/<id>` | Autor o `admin` | Detalle con `estudio`, `revision`, `archivos` (nombre, tamaño, huella, antivirus), `historial`, `bbox` (S, N, O, E), `crs`, `geometrias` y `atributos`. |
| GET | `/cargas/<id>/geojson` | Autor o `admin` | Vista previa simplificada (hasta 20 000 entidades; `truncada` si hay más). 404 si no tiene entidades (por ejemplo, un GeoTIFF). |
| POST | `/cargas/<id>/estado` | `admin` | `{ estado, nota }`. Devuelve el detalle. 409 si la transición no está permitida o la carga no tiene entidades; 422 sin nota al devolver o archivar. Publicar archiva la versión publicada anterior de la misma capa. |
| DELETE | `/cargas/<id>` | `admin` | Solo archivadas (409 si no). Borra entidades, archivos e historial; la bitácora conserva el registro. `{ eliminada: id }`. |
| GET | `/capas` | Sin sesión o con sesión | `{ capas: [...] }` con ficha, `bbox`, `simbologia` y `versiones`. Sin sesión, solo las de acceso «Pública». |
| GET | `/capas/<id>.geojson` | Sin sesión o con sesión | Geometría completa, enviada por partes. 404 para una «Interna» sin sesión. |
| PUT | `/capas/<id>/estilo` | `admin` | `{ simbologia }` (objeto de hasta 64 KB, o `null` para la original). |

Estados de una carga: `recibida` (en cuarentena; la revisa el worker) → `en_revision` (pasó la revisión automática y
espera a la administración) o `requiere_correccion` (con el motivo en `revision`). Desde ahí la administración la aprueba,
publica, devuelve o archiva (`POST /cargas/<id>/estado`; ver la tabla de transiciones en el [README](../README.md#referencia-de-la-api)).

Revisión automática (worker, tarea `cargas.procesar`):

0. Si la cola (Redis) no responde al subir la capa, la carga queda guardada en `recibida` con el aviso «Revisión
   automática en espera», sin borrar sus archivos. `python manage.py reencolar_cargas` la vuelve a pedir (es seguro
   repetirlo: solo actúa sobre cargas `recibida`).
1. **ClamAV** escanea cada archivo; si encuentra algo, la carga se devuelve y sus archivos se borran.
2. **Contenido**: un Shapefile admite también `.qpj` (QGIS) y los índices `.sbn` y `.sbx` (ArcGIS); un ZIP con un Shapefile
   incompleto puede venir con los componentes que faltan aparte. Cada archivo debe ser lo que dice su extensión (firmas de programas, HTML, ZIP, Shapefile, dBASE,
   GeoPackage y TIFF); ZIP sin rutas peligrosas, cifrado, programas, anidados ni bombas; KML, GPX y XML sin DOCTYPE ni
   entidades (XXE); Excel sin macros ni objetos incrustados.
3. **GDAL/OGR** lee la capa (dentro de un ZIP o KMZ con `/vsizip/`) y toma el sistema de referencia del archivo, el
   declarado o, si las coordenadas son grados, WGS 84. Convierte a EPSG:4326, quita Z y M, repara las geometrías
   inválidas con `make_valid` y guarda cada entidad en PostGIS con sus atributos. CSV y Excel usan las columnas X e Y
   del `mapeo`.
4. El reporte queda en `revision` como `[nivel, título, detalle]` (`ok`, `info`, `warn`, `err`).

Respuesta de sesión:

```json
{
  "usuario": { "id": 1, "usuario": "maria", "nombre": "María López", "correo": "", "cargo": "Coordinación", "rol": "admin", "demo": false },
  "expira": 1795190400000,
  "inactividadMinutos": 30
}
```

Punto:

```json
{
  "id": "P-3b77810b0f", "name": "Muestra de suelo 01", "lat": 19.8452, "lon": -90.5231, "altitude": 12.5,
  "property": "Parcela A", "author": "Brigada A", "type": "Muestra de suelo", "description": "",
  "date": "2026-11-20", "time": "10:30", "photo": "puntos/P-3b77810b0f/foto", "creadoPor": "maria"
}
```

Reglas de un punto (las mismas de la interfaz): latitud de 14 a 22, longitud de -93 a -86, altitud de -500 a 9 000 m
u omitida, fecha `AAAA-MM-DD`, hora `HH:MM`, nombre y predio de hasta 120 caracteres, descripción de hasta 1 000.
El `id` lo genera siempre el servidor. En `photo` se manda una imagen como `data:image/png|jpeg|webp;base64,...`;
si la clave no viene se conserva la actual y si viene vacía se quita.

## Seguridad

- **Configuración que falla cerrada:** sin clave secreta u hosts permitidos el servicio no arranca en producción.
- **Sesión:** cookie `HttpOnly`, `SameSite=Strict` y, en producción, `Secure` con prefijo `__Host-`. La clave de sesión cambia al entrar. Caduca a los 30 min sin actividad y a las 8 h aunque haya actividad.
- **Fuerza bruta:** cinco fallos en 15 minutos bloquean la cuenta (también si se alterna usuario y correo) y 30 fallos bloquean la dirección. Durante el bloqueo no se comprueba la contraseña.
- **Sin enumeración de cuentas:** mismo mensaje y tiempo de cálculo para cuenta inexistente, contraseña errónea o cuenta sin perfil.
- **Permisos en cada petición:** una cuenta sin perfil no entra; solo el autor o `admin` cambia un punto.
- **CSRF** con el middleware de Django y además la cabecera `X-Requested-With` obligatoria.
- **Fotografías:** se abren y se vuelven a guardar con Pillow, lo que valida que sean imágenes reales y elimina los metadatos (incluida la ubicación EXIF). Se guardan con el id del servidor en una carpeta que nginx no sirve, y se entregan con `Content-Security-Policy: sandbox` y `nosniff`.
- **Bitácora de solo agregar:** accesos, fallos, cierres, caducidades y cambios en los puntos. El código no puede editar ni borrar registros. Nunca guarda contraseñas.
- **Contraseñas** con los validadores de Django (mínimo 12 caracteres, no comunes, no solo números).

## Producción

1. Instalar dependencias de producción:

```bash
pip install -r requirements-prod.txt
```

2. Definir las variables de [.env.example](.env.example) en el servicio del sistema.
3. Migrar y crear la primera cuenta de administración con `manage.py migrate` y `manage.py crear_usuario`.
4. Arrancar con gunicorn escuchando solo en el equipo local:

```bash
gunicorn config.wsgi --bind 127.0.0.1:8000 --workers 3
```

5. Instalar ClamAV (`apt install clamav-daemon`) con `TCPSocket 3310`, `TCPAddr 127.0.0.1`, `StreamMaxLength 210M`,
   `MaxFileSize 210M` y `MaxScanSize 1024M` en `clamd.conf`, y definir `GEOPORTAL_CLAMAV_HOST=127.0.0.1`.
6. Arrancar el worker de Celery con las mismas variables (Redis local, sin exponerlo a la red):

```bash
celery -A config worker --loglevel INFO --concurrency 2
```

7. nginx reenvía `/api/` a `127.0.0.1:8000` según [deploy/nginx-seguridad.conf](../deploy/nginx-seguridad.conf).

Pendiente de verificar en un servidor real: gunicorn, el worker de Celery con Redis, ClamAV como servicio del sistema, PostgreSQL con PostGIS fuera de la integración continua y la configuración con TLS.
La guía de operación completa es parte de la fase 6.

## Estructura

```text
backend/
├── manage.py
├── requirements.txt          # Django, Django REST Framework, Celery con Redis y Pillow
├── requirements-prod.txt     # + gunicorn y psycopg (GDAL y GEOS se instalan en el sistema)
├── Dockerfile, docker-compose.yml  # Desarrollo y pruebas con PostGIS, Redis y ClamAV sin instalar nada más
├── .env.example              # Plantilla de variables (sin secretos)
├── config/                   # Configuración, rutas, WSGI y aplicación Celery
├── nucleo/                   # Errores JSON, cabeceras, bitácora, salud, base de DRF, chequeos, tarea de prueba y ayudas de pruebas
├── cuentas/                  # Perfil y rol, sesión, bloqueo por intentos, comando crear_usuario
├── puntos/                   # Modelo, validación, fotografías y vistas de los puntos de campo
└── cargas/                   # Cuarentena, antivirus, lectura con GDAL, tarea del worker y vistas DRF de las cargas
```
