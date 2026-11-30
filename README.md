# DeltaMap-CEDESU

Geoportal para reunir, revisar, consultar y publicar con control la información geográfica de los estudios del CEDESU, Universidad Autónoma de Campeche.

[![CI](https://github.com/afedo-al/Geoportal_UACAM/actions/workflows/ci.yml/badge.svg)](https://github.com/afedo-al/Geoportal_UACAM/actions/workflows/ci.yml)
![Vue 3](https://img.shields.io/badge/Vue-3.5-42b883)
![Vite 7](https://img.shields.io/badge/Vite-7-646cff)
![OpenLayers 10](https://img.shields.io/badge/OpenLayers-10-1f6b75)
![Django 5.2](https://img.shields.io/badge/Django-5.2-0c4b33)
![PostGIS 3.4](https://img.shields.io/badge/PostGIS-3.4-336791)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ed)
![Pruebas](https://img.shields.io/badge/pruebas-61%20web%20%C2%B7%20125%20backend-informational)
![Licencia](https://img.shields.io/badge/licencia-sin%20definir-lightgrey)

> Este repositorio es una implementación de desarrollo. No es el repositorio oficial de la UACAM ni del CEDESU.

## Resumen

El CEDESU genera mapas, coordenadas, fotografías y hojas de cálculo que hoy están repartidos entre computadoras, carpetas y formatos. DeltaMap-CEDESU ofrece un solo lugar para consultarlos en un mapa, documentarlos con una ficha, revisarlos antes de publicarlos y registrar puntos de campo.

Lo que lo distingue:

- **Revisión antes de publicar.** Cada capa pasa por una revisión automática en el servidor (antivirus, contenido y lectura con GDAL) y por estados explícitos; solo una persona administradora la publica.
- **Validación por contenido, dos veces.** Cada archivo se identifica por lo que contiene, no por su extensión: primero en el navegador (en un Web Worker, sin congelar la pantalla) y otra vez en el servidor.
- **Procedencia visible.** Cada dato de la ficha indica si viene del archivo, es una sugerencia o un valor por defecto.
- **Mapa base sin límites administrativos.** El fondo no dibuja fronteras, para que no se confundan con los datos de investigación.
- **Sin instalación para quien consulta.** Funciona en el navegador, en escritorio y en celular.

### Estado actual

| Bloque | Estado |
|---|---|
| Interfaz web (Vue 3 + OpenLayers 10) | Completa: inicio, mapa, catálogo, carga, captura GPS y revisión |
| Mapa base «Sin límites» (MapTiler, estilo vectorial) | Hecho (fase 1) |
| Sesiones, roles, bitácora y puntos de campo con fotografías | Hecho (fases 0 a 2) |
| GeoDjango y PostGIS | Hecho (fase C) |
| Cargas: cuarentena, Redis y Celery, ClamAV, GDAL/OGR y Django REST Framework | Hecho (fase D) |
| Revisión por la administración, publicación y `/capas` | Pendiente (fase E) |
| Teselas vectoriales con Martin | Pendiente (fase F) |
| Despliegue real, respaldos, monitoreo y segundo factor | Pendiente (fase G) |

Detalle en [Limitaciones y hoja de ruta](#limitaciones-y-hoja-de-ruta).

## Índice

- [Características](#características)
- [Arquitectura](#arquitectura)
- [Inicio rápido](#inicio-rápido)
- [Guía de arranque en Windows](#guía-de-arranque-en-windows)
- [Administración de cuentas](#administración-de-cuentas)
- [Configuración](#configuración)
- [Despliegue](#despliegue)
- [Seguridad y privacidad](#seguridad-y-privacidad)
- [Referencia de la API](#referencia-de-la-api)
- [Modelo de datos](#modelo-de-datos)
- [Pruebas](#pruebas)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Limitaciones y hoja de ruta](#limitaciones-y-hoja-de-ruta)
- [Autor y licencia](#autor-y-licencia)

## Características

**Inicio** (`#/bienvenida`)
- Mapa de Campeche con recorrido por las cabeceras municipales, sobre el fondo «Sin límites».
- Accesos según el perfil: el público ve mapa y catálogo; con sesión se suman Carga, Captura GPS y Revisión.
- Lista de estudios del catálogo con acceso a su ficha.

**Mapa** (`#/`)
- Capas que se encienden y apagan.
- Tres mapas base: **Sin límites** (predeterminado: calles, carreteras y nombres de lugares, sin líneas administrativas), **Satélite** y **Topográfico**.
- Consulta de atributos de cada entidad y herramientas de medición de distancias y áreas.
- Búsqueda de lugares de Campeche, capas y coordenadas.
- Coordenadas en WGS 84 y UTM 15N/16N.
- Simbología al estilo de QGIS. El panel abre con la **simbología original de la capa** (por ejemplo, municipios graduados por densidad con sus cortes manuales, o climas agrupados por reglas) y permite cambiar solo sus propiedades; una insignia indica si es la original o una modificada, y «Restablecer original» la recupera. Tipos: **Símbolo único**, **Categorizado** (un color por valor), **Graduado** (rampas de color, cortes manuales de la capa o cinco métodos —intervalo igual, cuantil, cortes naturales de Jenks, desviación estándar y cortes redondeados—, de 2 a 9 clases, histograma con los cortes y tabla de clases con recuento y casilla para ocultar cada una) y **Por reglas** (cada grupo es una expresión sobre un campo). La leyenda de la capa refleja la simbología aplicada.

**Catálogo** (`#/catalogo`)
- Búsqueda por título, tema o fuente y filtros por tema y año.
- Ficha por estudio: resumen, responsable, licencia, cobertura, calidad y linaje, atributos y versiones.
- Copiar cita y exportar la ficha en XML.

**Carga de datos** (`#/carga`, con sesión)
- Lectura y validación en el navegador de GeoJSON, Shapefile (también en ZIP), KML/KMZ, GPX, CSV y Excel; GeoPackage y GeoTIFF se validan en el navegador y los interpreta el servidor.
- Vista previa en mapa, ficha de estudio por capa y aviso si ya existe una capa publicada con el mismo nombre (actualizar o crear capa nueva).
- Con servidor, cada capa se envía a cuarentena y el worker la revisa: antivirus, contenido, lectura con GDAL y conversión a WGS 84. Termina en «En revisión» o en «Requiere corrección» con el motivo.

**Captura GPS** (`#/gps`, con sesión)
- Registro de puntos con ubicación del dispositivo, clic en el mapa o coordenadas escritas (grados o UTM).
- Altitud, predio, autor, tipo, descripción y fotografía (hasta 2 MB).
- Importación de Excel con columnas `Name`, `X`, `Y`, `Autor`; X e Y se detectan como grados WGS 84 o metros UTM.
- Los Excel importados se ven como tabla editable, se eliminan por fila o completos, y generan una capa en Carga.
- Con servidor, los puntos se comparten con todo el equipo. Exportación a CSV.

**Revisión** (`#/revision`, con sesión)
- Lista de cargas con totales por estado, detalle con el reporte de la revisión automática, archivos, historial y vista previa.
- Estados: recibida, en revisión, requiere corrección, aprobada, publicada y archivada, con nota obligatoria al devolver o archivar.
- Al publicar una nueva versión se archiva la anterior de la misma capa; solo las archivadas se pueden eliminar. Aprobar, publicar y archivar en el servidor es la fase E; mientras tanto ese flujo solo funciona en el modo local de desarrollo.

## Arquitectura

```mermaid
flowchart LR
  subgraph NAV["Navegador"]
    UI["Vistas Vue y componentes"]
    ST["Estado compartido (stores)"]
    WK["Web Worker: validación de archivos"]
    OL["OpenLayers + ol-mapbox-style"]
    UI --> ST
    ST --> WK
    ST --> OL
  end
  NGINX["nginx: sitio estático, TLS y proxy /api"]
  subgraph SRV["Servicio de publicación (Django + DRF)"]
    API["Sesiones, roles y puntos de campo"]
    CARGAS["Cargas: cuarentena y estado"]
    PEND["Publicación y /capas (fase E)"]
  end
  REDIS[("Redis: cola de tareas")]
  WORKER["Worker Celery: ClamAV, contenido y GDAL"]
  CLAM["ClamAV (clamd)"]
  DB[("PostgreSQL + PostGIS")]
  DATOS[("Carpeta de datos: fotografías y cuarentena")]
  MARTIN["Martin: teselas MVT (fase F)"]
  TILES["Mapas base: MapTiler, Esri, OpenTopoMap"]
  NAV -->|"HTTPS"| NGINX
  NGINX -->|"/api"| API
  NGINX -->|"/api/cargas"| CARGAS
  API --> DB
  API --> DATOS
  CARGAS --> DB
  CARGAS --> DATOS
  CARGAS -->|"tareas"| REDIS
  REDIS --> WORKER
  WORKER --> CLAM
  WORKER --> DATOS
  WORKER --> DB
  DB -.-> MARTIN
  OL -->|"fondo"| TILES
```

En desarrollo, todo el servidor (Django, worker, Redis, ClamAV y PostGIS) corre con **Docker Compose**; la interfaz corre con Vite y llega a la API por un proxy. Ver [Inicio rápido](#inicio-rápido).

Decisiones clave:

| Decisión | Motivo |
|---|---|
| Sitio estático (Vue 3 + Vite) | Se publica en cualquier servidor web y no requiere servidor de aplicaciones para consultar. |
| Rutas con `#/` (hash) | El servidor nunca necesita devolver `index.html` para otra ruta. |
| Validación en un Web Worker | Un Shapefile grande no congela la interfaz. |
| Revisión en el navegador solo como primera barrera | El servidor repite todas las validaciones; el JavaScript se puede saltar. |
| Django con GeoDjango y PostGIS | Sesiones con cookie y CSRF, migraciones y geometrías con índice espacial (de ahí saldrán las teselas de Martin). |
| Django REST Framework para las vistas nuevas | Serialización y validación de las cargas, con los mismos errores `{ "detalle": ... }` que el resto de la API. |
| Celery + Redis para las cargas | El antivirus y GDAL pueden tardar; se hacen en un worker sin bloquear la petición. Mensajes solo en JSON. |
| ClamAV antes de abrir cualquier archivo | Lo infectado se borra de la cuarentena y nunca llega a GDAL. |
| Mapa base vectorial de MapTiler | Estilo propio sin límites administrativos; el plan gratuito solo da estilos vectoriales de los mapas propios. |
| Configuración solo por variables de entorno | Ningún secreto en el código; sin clave secreta el servicio no arranca en producción. |
| Bitácora de solo agregar | Accesos y cambios quedan registrados y el código no puede editarlos ni borrarlos. |

## Inicio rápido

### 1. Interfaz sola (modo de demostración)

Requiere Node.js 20.19 o superior y acceso a internet para instalar dependencias (SheetJS se descarga de `cdn.sheetjs.com`).

```bash
git clone https://github.com/afedo-al/Geoportal_UACAM.git
```

```bash
cd Geoportal_UACAM/web
```

```bash
npm ci
```

```bash
npm run dev
```

La aplicación queda en `http://127.0.0.1:5174`. Sin servidor existe una cuenta de demostración que se valida en el navegador (sus datos aparecen en el diálogo «Iniciar sesión») y la revisión funciona en modo local, solo en la pestaña. No protege nada y no está en el build de producción.

Para ver el fondo «Sin límites», crea `web/.env.local` (no se sube a Git) con la clave y el estilo de MapTiler; sin ellos el mapa usa «Satélite»:

```text
VITE_MAPTILER_KEY=tu-clave-de-maptiler
VITE_MAP_STYLE_ID=01a22509-ab87-7148-8b3d-b332d61430d8
```

Vite lee ese archivo solo al arrancar: después de cambiarlo, reinicia `npm run dev`.

### 2. Proyecto completo con Docker (recomendado)

Con [Docker Desktop](https://www.docker.com/products/docker-desktop/) no hace falta instalar Python, GDAL, PostgreSQL, Redis ni ClamAV en el equipo. Desde `backend/`:

```bash
cd backend
```

```bash
docker compose up -d
```

Levanta cinco contenedores:

| Servicio | Imagen | Para qué |
|---|---|---|
| `db` | `postgis/postgis:16-3.4` | Base de datos con PostGIS, en `127.0.0.1:5433`. |
| `redis` | `redis:7.4-alpine` | Cola de tareas (sin puerto publicado). |
| `clamav` | `clamav/clamav:1.4` | Antivirus de las cargas (sin puerto publicado). La primera vez descarga sus firmas, unos minutos y ~300 MB. |
| `api` | Construida con `backend/Dockerfile` (Python 3.12, GDAL 3.10) | Servicio Django en `http://127.0.0.1:8000`, con el código montado para ver los cambios al momento. |
| `worker` | La misma de `api` | Worker de Celery que revisa las cargas. |

La primera vez, migra la base y crea una cuenta de administración (detalle y política de contraseñas en [Administración de cuentas](#administración-de-cuentas)):

```bash
docker compose run --rm api python manage.py migrate
```

```bash
docker compose run --rm api python manage.py crear_usuario maria --rol admin --nombre "María López"
```

Comprueba que el servicio responde:

```bash
curl http://127.0.0.1:8000/api/salud
```

Después arranca la interfaz contra ese servicio, desde `web/`. Hacen falta **las dos** variables: `VITE_API_BASE` para que la interfaz use la API y `GEOPORTAL_API` para que Vite la redirija a Django.

```bash
VITE_API_BASE=/api GEOPORTAL_API=http://127.0.0.1:8000 npm run dev
```

En PowerShell:

```powershell
$env:VITE_API_BASE='/api'; $env:GEOPORTAL_API='http://127.0.0.1:8000'; npm run dev
```

El procedimiento detallado, con verificaciones y solución de problemas, está en la [Guía de arranque en Windows](#guía-de-arranque-en-windows). Con eso, «Iniciar sesión» usa las cuentas reales, los puntos de campo se comparten y las cargas pasan por la revisión automática del servidor.

Comandos útiles de Docker, desde `backend/`:

| Comando | Qué hace |
|---|---|
| `docker compose up -d` | Arranca (o reanuda) todos los servicios. |
| `docker compose ps` | Estado de los contenedores. |
| `docker compose logs -f worker` | Sigue lo que hace el worker (revisión de cargas). |
| `docker compose run --rm api python manage.py test` | Pruebas del servicio contra PostGIS, Redis y ClamAV. |
| `docker compose exec worker celery -A config call nucleo.ping` | Comprueba que el worker recibe tareas (responde `pong` en sus registros). |
| `docker compose build` | Reconstruye la imagen tras cambiar `requirements*.txt` o el `Dockerfile`. |
| `docker compose run --rm api python manage.py reencolar_cargas` | Vuelve a pedir la revisión de las cargas que quedaron en «Recibida» (por ejemplo, si Redis o el worker estuvieron caídos). |
| `docker compose down` | Apaga los contenedores y conserva los datos. |
| `docker compose down -v` | Apaga y **borra** los datos (base, cola, firmas de ClamAV, fotografías y cuarentena). |

Los datos viven en volúmenes de Docker (`postgis`, `redis`, `clamav` y `datos`), no en el disco de Windows: así el antivirus del equipo no bloquea los archivos de la cuarentena antes que ClamAV. Este entorno es **solo para desarrollo**: la contraseña de la base es fija y `DEBUG` está activo. Para trabajar sin Docker, ver [backend/README.md](backend/README.md#puesta-en-marcha-desarrollo-sin-docker).

### Comandos de la interfaz

Desde `web/`:

| Comando | Qué hace |
|---|---|
| `npm run dev` | Servidor de desarrollo en el puerto 5174. |
| `npm test` | Pruebas unitarias con `node --test`. |
| `npm run build` | Compila a `web/dist` (con copias `.gz` y `.br`). |
| `npm run preview` | Sirve `web/dist` en `http://127.0.0.1:5175` con cabeceras de seguridad. |
| `npm run start` | Compila y sirve en un solo paso. |
| `npm run verify` | Pruebas y build; es lo que ejecuta la integración continua. |

No abras `web/dist/index.html` con doble clic: los navegadores no cargan módulos desde `file://`.

## Guía de arranque en Windows

Procedimiento completo para levantar el entorno de desarrollo (servicio en Docker e interfaz web) en Windows 10 u 11 con PowerShell. La primera vez toma unos diez minutos, sobre todo por la descarga de imágenes y de las firmas de ClamAV; las siguientes, menos de un minuto.

### Requisitos previos

| Requisito | Versión | Comprobación |
|---|---|---|
| Docker Desktop (con WSL 2) | 4.x o superior | `docker version` muestra las secciones *Client* y *Server*. |
| Node.js | 20.19 o superior | `node --version` |
| Git | Cualquiera reciente | `git --version` |
| Clave de MapTiler | Opcional | `web/.env.local` con `VITE_MAPTILER_KEY` y `VITE_MAP_STYLE_ID` (ver [Configuración](#configuración)). Sin ella el mapa usa «Satélite». |

Se trabaja con **dos terminales de PowerShell**: una para el servicio (`backend/`) y otra para la interfaz (`web/`).

### Arranque

**Paso 1. Iniciar Docker Desktop.** Ábrelo desde el menú Inicio y espera a que el indicador de la esquina inferior izquierda muestre **Engine running**.

**Paso 2. Levantar los servicios.** En la primera terminal:

```powershell
cd C:\ruta\a\Geoportal_UACAM\backend
```

```powershell
docker compose up -d
```

Verificación: el siguiente comando debe listar `api`, `clamav`, `db`, `redis` y `worker` en estado *Up*. La primera vez, `clamav` tarda unos minutos en pasar a *healthy* mientras descarga sus firmas; el resto del sistema ya funciona.

```powershell
docker compose ps
```

**Paso 3. Preparar la base de datos.** Solo la primera vez, o después de actualizar el código con migraciones nuevas:

```powershell
docker compose run --rm api python manage.py migrate
```

**Paso 4. Comprobar el servicio.** Debe responder `{"estado": "ok"}`:

```powershell
curl.exe http://127.0.0.1:8000/api/salud
```

**Paso 5. Crear la primera cuenta de administración.** Solo la primera vez; ver [Administración de cuentas](#administración-de-cuentas).

**Paso 6. Arrancar la interfaz.** En la segunda terminal:

```powershell
cd C:\ruta\a\Geoportal_UACAM\web
```

La primera vez, instala las dependencias:

```powershell
npm ci
```

Arranca la interfaz conectada al servicio. Las dos variables son necesarias: `VITE_API_BASE` activa el uso de la API y `GEOPORTAL_API` indica a Vite adónde redirigir `/api`.

```powershell
$env:VITE_API_BASE='/api'; $env:GEOPORTAL_API='http://127.0.0.1:8000'; npm run dev
```

**Paso 7. Verificar en el navegador.** Abre `http://127.0.0.1:5174` e inicia sesión con una cuenta del servicio. El arranque es correcto si:

- la barra superior muestra **Carga**, **Captura GPS** y **Revisión**;
- el mapa abre con el fondo **Sin límites** (o **Satélite** si no hay clave de MapTiler);
- la barra de estado del mapa indica **Mapa base: en línea**.

### Apagado

1. En la terminal de la interfaz, detén Vite con **Ctrl + C**.
2. En la terminal del servicio, detén los contenedores. Los datos se conservan en los volúmenes de Docker:

```powershell
docker compose down
```

3. Cierra Docker Desktop si no lo vas a usar.

> `docker compose down -v` elimina también los volúmenes: base de datos, cola, firmas de ClamAV, fotografías y cuarentena. Úsalo solo para empezar desde cero.

### Solución de problemas

| Síntoma | Causa probable | Solución |
|---|---|---|
| `docker` no se reconoce como comando | La terminal se abrió antes de instalar Docker Desktop. | Abre una terminal nueva. |
| `failed to connect to the docker API … dockerDesktopLinuxEngine` | Docker Desktop no está en marcha. | Repite el paso 1 y espera a *Engine running*. |
| `port is already allocated` o `Port 5174 is in use` | Otro proceso usa el puerto (8000, 5433 o 5174). | Cierra la otra instancia; `Get-NetTCPConnection -LocalPort 5174` muestra qué proceso lo ocupa. |
| `clamav` en *starting* y las cargas se quedan en «Recibida» | ClamAV sigue descargando sus firmas. | Espera unos minutos; `docker compose logs -f clamav` muestra el avance. El worker reintenta solo. |
| El diálogo de acceso ofrece la cuenta de demostración | La interfaz arrancó sin `VITE_API_BASE`. | Detén Vite y repite el paso 6 con las dos variables. |
| El mapa abre en «Satélite» con un aviso de MapTiler | Falta `web/.env.local`, o la clave no admite el origen. | Revisa el archivo y los orígenes permitidos de la clave en MapTiler. |
| Un cambio en `web/.env.local` no se refleja | Vite lee ese archivo solo al arrancar. | Reinicia `npm run dev` y recarga con **Ctrl + Shift + R**. |

## Administración de cuentas

El geoportal no tiene registro público: las cuentas se crean y se gestionan solo desde la línea de comandos del servicio, por una persona con acceso al servidor. Cada cuenta tiene uno de dos roles:

| Rol | Puede |
|---|---|
| `admin` | Todo lo de investigación, más ver todas las cargas, modificar o borrar cualquier punto de campo y, en la fase E, aprobar, publicar y archivar capas. |
| `investigador` | Iniciar sesión, enviar cargas y ver las propias, y registrar puntos de campo (modifica o borra solo los suyos). |

### Política de contraseñas

- Al menos **12 caracteres**, sin parecerse al usuario, al nombre ni al correo, y que no sean una contraseña común ni solo números. El servicio rechaza las que no cumplen.
- La contraseña se escribe de forma interactiva y no se muestra en pantalla. **Nunca** se pasa como argumento, se guarda en el repositorio ni se escribe en la documentación.
- Se entrega a la persona por un canal privado. Una contraseña provisional se cambia en cuanto la cuenta esté validada.
- Tras cinco intentos fallidos la cuenta se bloquea temporalmente.

### Operaciones

Los comandos se ejecutan desde `backend/` con los servicios en marcha. Los ejemplos usan la cuenta ficticia `jperez`; sustitúyela por la real.

**Crear una cuenta.** Pide la contraseña dos veces. Para una cuenta de investigación, usa `--rol investigador`:

```powershell
docker compose run --rm api python manage.py crear_usuario jperez --rol admin --nombre "Juan Pérez" --cargo "Coordinación" --correo jperez@ejemplo.mx
```

**Cambiar la contraseña:**

```powershell
docker compose run --rm api python manage.py changepassword jperez
```

**Listar las cuentas** con su rol y si están activas:

```powershell
docker compose run --rm api python manage.py shell -c "from cuentas.models import Perfil; [print(p.usuario.username, p.rol, 'activa' if p.usuario.is_active else 'inactiva') for p in Perfil.objects.select_related('usuario')]"
```

**Desactivar una cuenta** (recomendado para retirar un acceso). La persona deja de poder entrar y se conservan su autoría y su historial:

```powershell
docker compose run --rm api python manage.py shell -c "from django.contrib.auth import get_user_model; get_user_model().objects.filter(username='jperez').update(is_active=False)"
```

**Reactivarla:**

```powershell
docker compose run --rm api python manage.py shell -c "from django.contrib.auth import get_user_model; get_user_model().objects.filter(username='jperez').update(is_active=True)"
```

**Eliminar una cuenta.** Es irreversible: los puntos y las cargas que creó quedan sin autor, y la bitácora conserva sus entradas sin la cuenta vinculada. Para corregir datos de una cuenta recién creada, elimínala y vuelve a crearla:

```powershell
docker compose run --rm api python manage.py shell -c "from django.contrib.auth import get_user_model; get_user_model().objects.filter(username='jperez').delete()"
```

En producción, los mismos comandos se ejecutan sin el prefijo de Docker, con el entorno del servicio cargado: `python manage.py crear_usuario …`, `python manage.py changepassword …`.

## Configuración

### Interfaz (`web/`)

| Variable | Cuándo se usa | Descripción | Valor por defecto |
|---|---|---|---|
| `VITE_API_BASE` | Al compilar y en `npm run dev` | Dirección del servicio de publicación, por ejemplo `/api`. Debe ser del mismo origen o HTTPS. | Sin definir: modo de demostración, sin servidor. |
| `GEOPORTAL_API` | `npm run dev` y `npm run preview` | Dirección a la que Vite redirige `/api` (en desarrollo, `http://127.0.0.1:8000`). Es una variable del sistema, no de `.env.local`. | Sin definir: sin proxy. |
| `VITE_MAPTILER_KEY` | Al compilar y en `npm run dev` | Clave de MapTiler para el fondo «Sin límites». Viaja en el navegador: restríngela en MapTiler a los dominios autorizados. | Sin definir: el mapa usa «Satélite». |
| `VITE_MAP_STYLE_ID` | Igual que la anterior | ID del mapa de MapTiler («DeltaMap calles sin límites»). | Sin definir: el mapa usa «Satélite». |
| `VITE_DEMO_LOCAL` | Al compilar | Con valor `1` y sin `VITE_API_BASE`, incluye la cuenta de demostración en el build. Solo para pruebas internas. | Sin definir: la cuenta solo existe en `npm run dev`. |

Las variables `VITE_*` pueden ir en `web/.env.local`, que Git ignora. La clave de MapTiler del plan gratuito admite una sola clave activa; en desarrollo se restringe a los orígenes `localhost` y `127.0.0.1` (sin protocolo ni puerto), y al publicar hay que agregar el dominio real y quitar `localhost`.

Para compilar con la API:

```bash
VITE_API_BASE=/api npm run build
```

En Git Bash para Windows antepón `MSYS_NO_PATHCONV=1`: si no, `/api` se convierte en una ruta de disco.

Constantes en código (no son variables de entorno): cierre por inactividad de 30 minutos en `web/src/config.js`; límites de carga del navegador en `web/src/lib/filecheck.js`.

### Servicio de publicación (`backend/`)

Todo se define con variables `GEOPORTAL_*`. Las principales:

| Variable | Descripción |
|---|---|
| `GEOPORTAL_SECRET_KEY`, `GEOPORTAL_ALLOWED_HOSTS` | Obligatorias en producción; sin ellas el servicio no arranca. |
| `GEOPORTAL_DATABASE_URL` | `postgresql://…` (PostGIS) o `sqlite:///…` (SpatiaLite, solo desarrollo). |
| `GEOPORTAL_REDIS_URL` | Cola de tareas; sin ella las tareas corren dentro de la petición y `check --deploy` avisa. |
| `GEOPORTAL_CLAMAV_HOST`, `GEOPORTAL_CLAMAV_PORT` | clamd para escanear las cargas; sin él no se escanean y `check --deploy` avisa. |
| `GEOPORTAL_DATA_DIR` | Carpeta de fotografías y cuarentena. nginx no debe servirla. |
| `GEOPORTAL_UPLOAD_MAX_MB`, `GEOPORTAL_UPLOAD_FILE_MAX_MB` | Tamaño máximo de una carga (400 MB) y de cada archivo (200 MB). |

La lista completa está en [backend/README.md](backend/README.md#configuración) y en la plantilla [backend/.env.example](backend/.env.example). Docker Compose ya define las de desarrollo. Los secretos se definen como variables de entorno del servidor, nunca en el código.

## Despliegue

El despliegue no está hecho; este es el procedimiento previsto (todo en el mismo servidor del CEDESU al inicio). La guía de producción del servicio está en [backend/README.md](backend/README.md#producción).

1. Compilar la interfaz con la API y la clave de MapTiler (restringida al dominio real):

```bash
cd web
```

```bash
VITE_API_BASE=/api npm run build
```

2. Servir `web/dist` con nginx e incluir [deploy/nginx-seguridad.conf](deploy/nginx-seguridad.conf) dentro del bloque `server` con TLS. Ese archivo define las cabeceras de seguridad, la compresión estática y el proxy de `/api` a `127.0.0.1:8000`.
3. Instalar PostgreSQL con PostGIS 3 y GDAL 3.9 o superior (Debian 13 trae GDAL 3.10).
4. Instalar Redis y ClamAV (`clamav-daemon`, con `StreamMaxLength 210M`) escuchando solo en el equipo local.
5. Arrancar el servicio con gunicorn en `127.0.0.1:8000` y el worker con `celery -A config worker`, con las mismas variables de entorno.
6. Correr `python manage.py check --deploy`: no debe dar avisos (avisa si faltan Redis o ClamAV).

Advertencias:

- **Respaldos:** la base de datos y la carpeta `GEOPORTAL_DATA_DIR` (fotografías y cuarentena) se respaldan juntas.
- **TLS obligatorio.** La ubicación del dispositivo y las cabeceras HSTS lo requieren.
- Publicar únicamente `web/dist`; no `docs/`, respaldos ni archivos temporales (el archivo de nginx ya lo bloquea).
- `client_max_body_size` está en 410 MB para cargas de hasta 400 MB.
- La política de seguridad de contenido (CSP) del build y la de nginx deben mantenerse iguales.
- Sin el servicio no hay persistencia: en modo de demostración, los puntos y las ediciones del catálogo se guardan solo en el navegador.

## Seguridad y privacidad

Medidas en la interfaz (detalle en [docs/seguridad.md](docs/seguridad.md)):

| Área | Medida |
|---|---|
| Archivos | Identificación por contenido (firmas), no por extensión; se rechazan ejecutables, scripts, HTML/SVG con código, PDF y comprimidos renombrados. |
| ZIP | Rechazo de rutas con `..`, cifrado, ejecutables, comprimidos anidados, más de 300 entradas y descompresión desproporcionada. |
| XML | KML y GPX con `DOCTYPE`, entidades u hojas de estilo externas se rechazan. |
| Shapefile | Validación de cabeceras, tamaños, coherencia entre `.shp`, `.shx` y `.dbf`. |
| CSV y Excel | Celdas que parecen fórmulas se marcan y se neutralizan al exportar; se rechazan macros y objetos incrustados. |
| Integridad | Huella SHA-256 por archivo y bloqueo de duplicados en el lote. |
| Límites | 60 capas y 400 MB por lote; 60 MB por archivo leído en el navegador; 20 MB por Excel de puntos; 2 000 filas por importación; 5 000 puntos guardados en el navegador. |
| Sitio | CSP restrictiva (sin scripts en línea ni de terceros, sin fuentes externas), `frame-ancestors 'none'`, `X-Content-Type-Options`, `Referrer-Policy`; en nginx se suman HSTS y `Permissions-Policy`. |
| Presentación | Vue escapa el texto; las ventanas del mapa se construyen con `textContent`. |
| API | Solo mismo origen o HTTPS; cabecera `X-Requested-With` y token CSRF en peticiones que modifican datos; tiempo máximo por petición. |
| Credenciales | El build de producción no contiene contraseñas; la cuenta de demostración queda fuera salvo `VITE_DEMO_LOCAL=1`. |

Medidas del servicio (detalle en [backend/README.md](backend/README.md#seguridad)):

- Configuración que falla cerrada sin clave secreta; cookies `HttpOnly` y `__Host-` en producción; caducidad por inactividad y absoluta; bloqueo tras cinco intentos fallidos; permisos comprobados en cada petición; bitácora de solo agregar.
- **Cargas:** cuarentena fuera de la raíz web con permisos `0700`/`0600` y nombres puestos por el servidor; la misma validación por contenido que el navegador, repetida; ClamAV antes de abrir nada; GDAL 3.9 o superior; mensajes de Celery solo en JSON y límite de tiempo por tarea.
- **Fotografías:** revalidadas por contenido, sin metadatos EXIF y servidas con `Content-Security-Policy: sandbox`.

Privacidad:

- La ubicación del dispositivo se consulta solo al pulsar «Usar mi ubicación» y no se envía a ningún servidor.
- No hay analítica ni scripts de terceros.
- Los mapas base se piden a MapTiler, Esri y OpenTopoMap; esos proveedores reciben la dirección IP y la zona consultada. El proyecto no usa teselas de OpenStreetMap ni de CARTO.

## Referencia de la API

Todas las rutas cuelgan de `/api` (`VITE_API_BASE`). La columna **Estado** indica qué ya responde el servicio de `backend/`; el resto es el contrato que la interfaz espera ([docs/api-contrato.md](docs/api-contrato.md)). Los errores responden `{ "detalle": "..." }`.

| Método | Ruta | Descripción | Estado |
|---|---|---|---|
| GET | `/salud` | El servicio y la base responden. | Hecho |
| GET | `/sesion` | Estado de la sesión actual; deja la cookie CSRF. | Hecho |
| POST | `/sesion` | Inicia sesión con usuario o correo (`usuario`, `contrasena`). | Hecho |
| DELETE | `/sesion` | Cierra la sesión. | Hecho |
| GET | `/demo` | Cuenta de demostración; 404 salvo en desarrollo configurado. | Hecho |
| GET | `/puntos` | Puntos de campo del equipo. | Hecho |
| POST | `/puntos` | Crea un punto. | Hecho |
| GET | `/puntos/<id>` | Un punto. | Hecho |
| PUT | `/puntos/<id>` | Edita un punto (autor o administración). | Hecho |
| DELETE | `/puntos/<id>` | Elimina un punto (autor o administración). | Hecho |
| POST | `/puntos/lote` | Crea varios puntos (importación de Excel). | Hecho |
| GET | `/puntos/<id>/foto` | Fotografía del punto. | Hecho |
| POST | `/cargas/` | Envía una capa (multipart: `archivos`, `capa`, `estudio` y opcionales `clave`, `modo`, `sha256`, `crs`, `mapeo`). Responde `recibida`; el worker la revisa. | Hecho |
| GET | `/cargas?estado=` | Cargas con totales por estado (la administración ve todas; quien investiga, las suyas). | Hecho |
| GET | `/cargas/<id>` | Detalle: ficha, reporte de revisión, archivos, historial, extensión y sistema de referencia. | Hecho |
| GET | `/cargas/<id>/geojson` | Vista previa simplificada. | Hecho |
| POST | `/cargas/<id>/estado` | Cambia el estado (`estado`, `nota`). | Pendiente (fase E) |
| DELETE | `/cargas/<id>` | Elimina una carga archivada. | Pendiente (fase E) |
| GET | `/capas` | Capas publicadas con su ficha, filtradas por acceso. | Pendiente (fase E) |
| GET | `/capas/<id>.geojson` | Geometría de una capa publicada. | Pendiente (fase E) |
| PUT | `/capas/<id>/estilo` | Guarda la simbología de una capa (`{ "simbologia": {...} }`). | Pendiente (fase E) |

Estados de una carga:

| Desde | Hacia | Quién |
|---|---|---|
| recibida | en revisión, requiere corrección | Revisión automática (worker) |
| en revisión | aprobada, requiere corrección, archivada | Administración (fase E) |
| aprobada | publicada, requiere corrección, archivada | Administración (fase E) |
| requiere corrección | en revisión, archivada | Administración (fase E) |
| publicada | archivada | Administración (fase E) |
| archivada | en revisión | Administración (fase E) |

## Modelo de datos

El servicio guarda en PostgreSQL con PostGIS:

| Tabla | Contenido |
|---|---|
| Perfil | Rol (`admin` o `investigador`) y cargo de cada cuenta. |
| Bitácora | Fecha, evento, cuenta, dirección y detalle; no se edita ni se borra. |
| Punto | Punto de campo; la ubicación es una geometría `Point` WGS 84 con índice espacial. La fotografía va a la carpeta de datos. |
| Carga | Versión de una capa: clave, versión, estado, ficha del estudio, reporte de revisión, extensión (`bbox`), sistema de referencia de origen, tipos de geometría y atributos. |
| ArchivoCarga | Archivo original en cuarentena: nombre, tamaño, huella SHA-256 y resultado del antivirus. |
| Entidad | Cada entidad de una carga, convertida a WGS 84 (geometría con índice espacial) con sus atributos en JSON. |
| EventoCarga | Historial de cada carga. |

**Estudio** (ficha de una capa; `web/src/lib/study-fields.js` y `backend/cargas/estudio.py`)

| Campo | Descripción | Obligatorio |
|---|---|---|
| `sTitle` | Título | Sí |
| `sTheme` | Tema (lista cerrada: Hidrología, Suelos, Riesgos, Vegetación, Topografía, Clima, División territorial, Fauna, Levantamiento de campo) | Sí |
| `sDate` | Fecha del estudio | Sí |
| `sResp` | Responsable | Sí |
| `sLic` | Licencia (CC BY 4.0, CC BY-NC 4.0, CC BY-NC 2.5 MX, Uso restringido) | Sí |
| `sAccess` | Acceso (Pública o Interna) | Sí |
| `sSource` | Fuente original | No |
| `sDesc` | Descripción | No |
| `sLineage` | Procedencia y metodología | No |
| `sKeywords` | Palabras clave | No |

**Carga** (lo que devuelve la API)

| Campo | Descripción |
|---|---|
| `id`, `layerKey`, `version` | Identificador, clave estable de la capa y número de versión. |
| `titulo`, `formato`, `crs`, `entidades`, `bbox` | Datos de la capa (`bbox` como S, N, O, E). |
| `estado`, `estadoTexto`, `transiciones`, `nota` | Estado actual y movimientos permitidos. |
| `autor`, `creada`, `actualizada` | Quién la envió y fechas. |
| `reemplazaId`, `reemplazaTitulo` | Versión publicada que esta reemplaza. |
| `archivos` | Nombre, tamaño, huella SHA-256 y antivirus de cada archivo. |
| `estudio`, `revision`, `historial` | Ficha, reporte `[nivel, título, detalle]` y movimientos. |

**Punto de campo**

| Campo | Descripción |
|---|---|
| `id`, `name`, `type`, `description` | Identificación y descripción. |
| `lat`, `lon`, `altitude` | Coordenadas WGS 84 y altitud en metros (-500 a 9 000, opcional). |
| `property`, `author` | Predio y autor. |
| `date`, `time`, `photo` | Fecha, hora y fotografía. |

**Almacenamiento en el navegador** (modo de demostración y preferencias)

| Clave | Contenido |
|---|---|
| `cedesuGPSPoints`, `cedesuGPSVersion` | Puntos de campo y versión del formato. |
| `cedesuGPSImports` | Índice de los Excel importados. |
| `cedesuLayerStyles` | Simbología editada. |
| `cedesuDatasetEdits`, `cedesuHiddenDatasets` | Fichas editadas y conjuntos ocultos de las capas de ejemplo. |

## Pruebas

Interfaz, desde `web/`:

```bash
npm test
```

Son 61 pruebas unitarias con `node --test`, sin dependencias adicionales:

| Archivo | Qué cubre |
|---|---|
| `coords.test.js` | Validación de latitud, longitud y altitud. |
| `geo.test.js` | Conversión WGS 84 y UTM, lectura de coordenadas, escalas y áreas. |
| `excel-points.test.js` | Detección de grados o UTM en las filas de un Excel. |
| `format.test.js` | Formatos, firmas de archivo, URL de fotos y neutralización de fórmulas. |
| `studyinfo.test.js` | Tema sugerido a partir del nombre y los campos de la capa. |
| `review-demo.test.js` | Flujo de revisión local, versiones, archivado y eliminación. |
| `gps-layer.test.js` | Conversión de puntos a capa. |
| `point-ids.test.js` | Identificadores de punto válidos y únicos. |
| `basemap-style.test.js` | Fuentes del estilo de MapTiler cambiadas por las del sitio y URL del estilo. |
| `classify.test.js` | Métodos de clasificación de la simbología (intervalo igual, cuantil, Jenks, desviación estándar, cortes redondeados), rampas, etiquetas, histograma, categorías, colores distintos por categoría, cortes manuales y reglas. |

Servicio de publicación, desde `backend/` con Docker:

```bash
docker compose run --rm api python manage.py test
```

Son 125 pruebas: sesiones, bloqueo por intentos, roles, CSRF, bitácora, puntos, lotes, fotografías, geometría PostGIS, tareas con Redis, cargas (formatos, rechazos y conversión con GDAL) y antivirus ([detalle](backend/README.md#pruebas)). Con el ClamAV de Compose corre además la detección real de la firma de prueba EICAR.

La integración continua ([.github/workflows/ci.yml](.github/workflows/ci.yml)) corre en cada push y pull request a `main`: `npm run verify` para la interfaz, y para el servicio las migraciones, las pruebas y `check --deploy` dentro de `python:3.12-slim-trixie` (GDAL 3.10) con PostGIS 16 y Redis 7.4. Allí el antivirus se prueba con un clamd falso que habla el mismo protocolo.

No hay pruebas automatizadas de las vistas de la interfaz ni de integración con navegador.

## Estructura del proyecto

```text
.
├── .github/workflows/ci.yml        # Pruebas y build de la interfaz y del servicio en cada cambio a main
├── backend/                        # Servicio de publicación (Django)
│   ├── Dockerfile                  # Python 3.12 + GDAL 3.10 (desarrollo y pruebas)
│   ├── docker-compose.yml          # PostGIS, Redis, ClamAV, servicio y worker
│   ├── config/                     # Configuración por variables de entorno, rutas, WSGI y Celery
│   ├── nucleo/                     # Errores JSON, cabeceras, bitácora, salud, base de DRF y chequeos
│   ├── cuentas/                    # Perfil y rol, sesión, bloqueo por intentos, crear_usuario
│   ├── puntos/                     # Puntos de campo (PostGIS), validación y fotografías
│   ├── cargas/                     # Cuarentena, antivirus, lectura con GDAL, tarea del worker y vistas DRF
│   └── .env.example                # Plantilla de variables sin secretos
├── deploy/
│   └── nginx-seguridad.conf        # Cabeceras de seguridad, CSP, compresión y proxy /api
├── docs/
│   ├── api-contrato.md             # Lo que la interfaz espera del servicio
│   ├── seguridad.md                # Controles de seguridad de la interfaz y del servicio
│   ├── propuesta_geoportal.md      # Propuesta y objetivos del proyecto (también en .docx)
│   ├── pendientes-y-plan-arquitectura.pdf  # Plan por fases del documento de arquitectura
│   ├── auditoria-fase-a.md         # Origen de las líneas moradas y línea base de rendimiento
│   ├── plan-implementacion-y-diseno.md
│   └── pruebas-revision-qgis.md    # Pruebas de revisión con QGIS
└── web/
    ├── index.html
    ├── vite.config.js              # CSP, compresión, preload y proxy de desarrollo
    ├── .env.local                  # Clave y estilo de MapTiler (no se versiona)
    ├── public/data/                # Capas de ejemplo en GeoJSON
    ├── src/
    │   ├── main.js, App.vue, router.js, config.js
    │   ├── views/                  # Inicio, Mapa, Catálogo, Carga, Captura GPS, Revisión
    │   ├── components/             # Barra superior, buscador, paneles, diálogos, ficha, mapas pequeños
    │   ├── stores/                 # Estado: ui, sesión, mapa, capas, carga, estudios, GPS
    │   ├── lib/
    │   │   ├── api.js              # Cliente de la API
    │   │   ├── filecheck.js        # Validación de archivos por contenido
    │   │   ├── ingest-core.js      # Lectura y validación de formatos geográficos
    │   │   ├── ingest.worker.js    # Ejecuta la lectura fuera del hilo principal
    │   │   ├── vector-basemap.js   # Capas de mapa base (estilo vectorial de MapTiler o teselas)
    │   │   ├── basemap-style.js    # Fuentes del estilo de MapTiler y URL del estilo
    │   │   ├── classify.js         # Clasificación de la simbología (métodos de QGIS, rampas, categorías)
    │   │   ├── studyinfo.js        # Metadatos que declaran los archivos
    │   │   ├── review-demo.js      # Flujo de revisión local de desarrollo
    │   │   └── geo.js, coords.js, format.js, ...
    │   └── styles/main.css         # Sistema de diseño
    └── tests/                      # Pruebas unitarias
```

## Limitaciones y hoja de ruta

Limitaciones actuales:

- **El servidor recibe y revisa las cargas, pero aún no las publica.** Faltan los cambios de estado por la administración, las capas publicadas y el filtro por acceso (fase E). Mientras tanto, la revisión y la publicación solo funcionan en el modo local de desarrollo, dentro de la pestaña.
- **Las ediciones del catálogo y la simbología se guardan solo en el navegador.**
- **Sin segundo factor de acceso.** La interfaz lo admite, pero el servicio todavía no lo pide.
- **No probado en un servidor real:** gunicorn, el worker y ClamAV como servicios del sistema, PostgreSQL con PostGIS fuera de Docker y el despliegue con TLS. Todo se probó en local con Docker Compose y en la integración continua.
- **El worker no está aislado de la red;** se hará en el despliegue (fase G).
- **Clave de MapTiler de desarrollo:** está restringida a `localhost` y `127.0.0.1`; al publicar hay que agregar el dominio real. Sin clave, el mapa usa «Satélite».
- **Capas de ejemplo.** Las de `web/public/data/` son de ejemplo; la de climas cita a CONABIO y las de municipios y entidades tienen su procedencia por documentar.
- La vista previa de GeoTIFF llegará al publicar rásteres.
- No hay pruebas automatizadas de las vistas de la interfaz ni de integración con navegador.

Hoja de ruta según el documento de arquitectura ([docs/pendientes-y-plan-arquitectura.pdf](docs/pendientes-y-plan-arquitectura.pdf)). Hechas: fases 0 a 2, 1 (mapa base sin límites), C (GeoDjango y PostGIS) y D (cargas con Redis, Celery, ClamAV, GDAL y DRF).

1. **Fase E · Revisión y publicación:** transiciones por rol, publicación atómica que archiva la versión anterior, `/capas` con filtro por acceso y eliminación de archivadas; conectar la pantalla Revisión y retirar el modo local del build.
2. **Fase F · Teselas MVT con Martin:** solo de datos publicados, por escala, con caché en nginx.
3. **Fase G · Operación y entrega:** TLS, respaldos, monitoreo, segundo factor, guía de operación y pruebas de aceptación con el CEDESU.
4. **Fases A y B · Medición y renderizado** con capas pesadas reales del CEDESU (no dependen del servidor).
5. Definir la licencia del proyecto y documentar la procedencia de las capas de ejemplo.

Fuera de alcance en esta etapa: análisis especializados sobre los mapas, registro de recorridos y conexión con sistemas de otras instituciones.

## Autor y licencia

Desarrollado por el equipo Digital Path, Facultad de Ingeniería, Universidad Autónoma de Campeche (UACAM), en colaboración con el Centro de Estudios para el Desarrollo Sustentable y Aprovechamiento de la Vida Silvestre (CEDESU), que aporta los requerimientos y la información geográfica.

Licencia: **sin definir**. El repositorio no incluye un archivo de licencia, por lo que los permisos de copia, modificación y distribución dependen de una decisión de la UACAM y del CEDESU. Los datos, logotipos y documentos institucionales pueden tener condiciones distintas a las del código y no deben redistribuirse sin autorización.
