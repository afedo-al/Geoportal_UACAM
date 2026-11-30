"""Recepción de archivos en cuarentena y revisiones que no necesitan GDAL.

La cuarentena vive en `DATA_DIR/cuarentena/<id de la carga>/`, con permisos solo para el servicio y nombres que pone el
servidor (`capa.<extensión>`), nunca el cliente. Mismas reglas que web/src/lib/filecheck.js (docs/seguridad.md).
"""
import hashlib
import os
import re
import shutil
import stat
import struct
import zipfile
from pathlib import Path, PurePosixPath

from django.conf import settings

from nucleo.http import ErrorApi

# Extensión → formato. Los «componentes» acompañan a un .shp; «metadatos» es el XML del estudio.
PRINCIPALES = {
    'geojson': 'geojson', 'json': 'geojson', 'shp': 'shapefile', 'zip': 'zip', 'kml': 'kml', 'kmz': 'kmz',
    'gpx': 'gpx', 'csv': 'csv', 'xlsx': 'xlsx', 'gpkg': 'gpkg', 'tif': 'geotiff', 'tiff': 'geotiff',
}
COMPONENTES = {'shx', 'dbf', 'prj', 'cpg', 'qpj', 'sbn', 'sbx'}   # .qpj de QGIS; .sbn y .sbx, índices espaciales de ArcGIS
METADATOS = {'xml'}
EJECUTABLES = {
    'exe', 'dll', 'com', 'bat', 'cmd', 'ps1', 'sh', 'bash', 'js', 'mjs', 'vbs', 'jar', 'msi', 'scr', 'php', 'phtml',
    'py', 'pl', 'rb', 'cgi', 'html', 'htm', 'svg', 'hta', 'lnk', 'apk', 'app', 'elf',
}
_CONTROL = re.compile(r'[\x00-\x1f\x7f]')
_BIDI = re.compile('[‎‏‪-‮⁦-⁩]')

ZIP_FIRMA = bytes([0x50, 0x4B, 0x03, 0x04])
SQLITE_FIRMA = b'SQLite format 3' + bytes([0])
TIFF_FIRMAS = (b'II*' + bytes([0]), b'MM' + bytes([0]) + b'*', b'II+' + bytes([0]), b'MM' + bytes([0]) + b'+')
BOM = bytes([0xEF, 0xBB, 0xBF])


def carpeta_cuarentena():
    return Path(settings.DATA_DIR) / 'cuarentena'


def carpeta_de(carga_id):
    return carpeta_cuarentena() / carga_id


def extension(nombre):
    nombre = nombre.lower()
    if nombre.endswith('.shp.xml'):
        return 'xml'
    return nombre.rsplit('.', 1)[-1] if '.' in nombre else ''


def _visible(texto):
    return _BIDI.sub('?', _CONTROL.sub('?', texto))[:80]


def revisar_nombre(nombre):
    """Rechaza nombres con rutas, caracteres de control o de dirección, ocultos, larguísimos o con doble extensión."""
    if not nombre:
        raise ErrorApi(422, 'Un archivo no tiene nombre.')
    if len(nombre) > 180:
        raise ErrorApi(422, f'El nombre «{_visible(nombre)}…» es demasiado largo (hasta 180 caracteres).')
    if _CONTROL.search(nombre) or _BIDI.search(nombre) or '/' in nombre or '\\' in nombre or nombre.startswith('.'):
        raise ErrorApi(422, f'El nombre «{_visible(nombre)}» no es válido.')
    partes = nombre.lower().split('.')
    if any(p in EJECUTABLES for p in partes[1:]):
        raise ErrorApi(422, f'«{nombre}» tiene una extensión de programa ejecutable.')
    ext = extension(nombre)
    if ext not in PRINCIPALES and ext not in COMPONENTES and ext not in METADATOS:
        raise ErrorApi(422, f'«{nombre}»: formato no admitido.')
    return ext


def clasificar(nombres):
    """Formato de la carga a partir de sus archivos: un solo archivo principal, o un Shapefile con sus componentes."""
    if not nombres:
        raise ErrorApi(422, 'Envía al menos un archivo.', campos=['archivos'])
    if len(nombres) > settings.CARGA_MAX_ARCHIVOS:
        raise ErrorApi(422, f'Se admiten hasta {settings.CARGA_MAX_ARCHIVOS} archivos por capa.')
    extensiones = [revisar_nombre(n) for n in nombres]
    if len(set(extensiones)) != len(extensiones):
        raise ErrorApi(422, 'Hay dos archivos del mismo tipo. Cada capa se envía por separado.')
    principales = [e for e in extensiones if e in PRINCIPALES]
    if len(principales) != 1:
        raise ErrorApi(422, 'Cada capa lleva un solo archivo de datos (por ejemplo, un .geojson, un .zip o un .shp con sus componentes).')
    formato = PRINCIPALES[principales[0]]
    componentes = {e for e in extensiones if e in COMPONENTES}
    if formato == 'shapefile':
        faltan = {'shx', 'dbf'} - componentes
        if faltan:
            raise ErrorApi(422, f'Al Shapefile le falta: {", ".join("." + f for f in sorted(faltan))}.')
    elif componentes and formato != 'zip':
        # Junto a un ZIP sí se admiten: son los que faltaban dentro del ZIP y la persona añadió aparte
        raise ErrorApi(422, f'Los archivos .{", .".join(sorted(componentes))} solo acompañan a un .shp o a un ZIP con un Shapefile.')
    return formato, extensiones


def guardar(carga_id, archivos):
    """Copia los archivos subidos a la cuarentena y calcula su huella. Devuelve [(nombre, ruta, tam, sha256)]."""
    maximo = settings.CARGA_ARCHIVO_MAX_MB * 1024 * 1024
    if sum(f.size for f in archivos) > settings.CARGA_MAX_MB * 1024 * 1024:
        raise ErrorApi(413, f'La capa supera los {settings.CARGA_MAX_MB} MB.')
    for f in archivos:
        if f.size > maximo:
            raise ErrorApi(413, f'«{f.name}» supera los {settings.CARGA_ARCHIVO_MAX_MB} MB por archivo.')
        if f.size == 0:
            raise ErrorApi(422, f'«{f.name}» está vacío.')
    destino = carpeta_de(carga_id)
    carpeta_cuarentena().mkdir(parents=True, exist_ok=True, mode=0o700)
    destino.mkdir(exist_ok=False, mode=0o700)
    guardados = []
    try:
        for f in archivos:
            ext = extension(f.name)
            ruta = 'capa.shp.xml' if ext == 'xml' else f'capa.{ext}'
            h = hashlib.sha256()
            with open(destino / ruta, 'xb') as salida:
                for trozo in f.chunks():
                    h.update(trozo)
                    salida.write(trozo)
            os.chmod(destino / ruta, stat.S_IRUSR | stat.S_IWUSR)
            guardados.append((f.name, ruta, f.size, h.hexdigest()))
    except BaseException:
        borrar(carga_id)
        raise
    return guardados


def borrar(carga_id):
    shutil.rmtree(carpeta_de(carga_id), ignore_errors=True)


# ---------------- contenido (lo revisa el worker antes de abrir con GDAL) ----------------
FIRMAS_PROHIBIDAS = [
    (b'MZ', 'un programa de Windows'), (bytes([0x7F]) + b'ELF', 'un programa de Linux'),
    (bytes([0xCF, 0xFA, 0xED, 0xFE]), 'un programa de macOS'), (bytes([0xCA, 0xFE, 0xBA, 0xBE]), 'un programa'),
    (b'#!', 'un script'), (b'%PDF', 'un PDF'), (b'Rar!', 'un RAR'), (bytes([0x37, 0x7A, 0xBC, 0xAF, 0x27, 0x1C]), 'un 7z'),
    (bytes([0x1F, 0x8B]), 'un GZIP'), (bytes([0x89]) + b'PNG', 'una imagen PNG'), (bytes([0xFF, 0xD8, 0xFF]), 'una imagen JPEG'),
]
VERSIONES_DBF = {0x02, 0x03, 0x04, 0x05, 0x30, 0x31, 0x43, 0x63, 0x83, 0x8B, 0xCB, 0xF5, 0xFB}


class Rechazo(Exception):
    """El contenido no es lo que dice ser: la carga vuelve a la persona con este motivo."""

    def __init__(self, titulo, detalle=''):
        super().__init__(titulo)
        self.titulo, self.detalle = titulo, detalle


def _cabeza(ruta, n=512):
    with open(ruta, 'rb') as f:
        return f.read(n)


def _sin_espacios(datos):
    if datos.startswith(BOM):
        datos = datos[3:]
    return datos.lstrip(b' \t\r\n')


def revisar_contenido(ruta, ext, nombre):
    """Identifica el archivo por su contenido, no por su extensión."""
    cabeza = _cabeza(ruta)
    es_zip = ext in ('zip', 'kmz', 'xlsx')
    for firma, que in FIRMAS_PROHIBIDAS:
        if cabeza.startswith(firma):
            raise Rechazo(f'«{nombre}» es {que}', 'El contenido no corresponde a un formato geográfico.')
    bajo = _sin_espacios(cabeza).lower()
    if not es_zip and ext not in ('shp', 'shx', 'dbf', 'gpkg', 'tif', 'tiff') and (
            bajo.startswith(b'<!doctype html') or bajo.startswith(b'<html') or b'<script' in bajo):
        raise Rechazo(f'«{nombre}» contiene HTML o código', 'El contenido no corresponde a un formato geográfico.')
    if es_zip and not cabeza.startswith(ZIP_FIRMA):
        raise Rechazo(f'«{nombre}» no es un archivo ZIP', 'El contenido no corresponde a la extensión.')
    if ext in ('shp', 'shx') and (len(cabeza) < 100 or struct.unpack('>i', cabeza[:4])[0] != 9994):
        raise Rechazo(f'«{nombre}» no es un {"Shapefile" if ext == "shp" else "índice .shx"}', 'Falta el código 9994 de la cabecera.')
    if ext == 'dbf' and (not cabeza or cabeza[0] not in VERSIONES_DBF):
        raise Rechazo(f'«{nombre}» no es una tabla dBASE', 'El primer byte no es una versión válida.')
    if ext == 'gpkg' and not (cabeza.startswith(SQLITE_FIRMA) and cabeza[68:72] == b'GPKG'):
        raise Rechazo(f'«{nombre}» no es un GeoPackage', 'Falta el identificador GPKG en la cabecera SQLite.')
    if ext in ('tif', 'tiff') and cabeza[:4] not in TIFF_FIRMAS:
        raise Rechazo(f'«{nombre}» no es un TIFF', 'La cabecera no es TIFF.')
    if ext in ('geojson', 'json') and not bajo.startswith(b'{'):
        raise Rechazo(f'«{nombre}» no es GeoJSON', 'Un GeoJSON empieza con «{».')
    if ext in ('kml', 'gpx', 'xml', 'prj', 'cpg', 'qpj', 'geojson', 'json', 'csv'):
        _revisar_texto(ruta, ext, nombre)
    if es_zip:
        revisar_zip(ruta, nombre, ext)


def _revisar_texto(ruta, ext, nombre):
    tam = os.path.getsize(ruta)
    if ext in ('prj', 'xml', 'cpg', 'qpj') and tam > 2 * 1024 * 1024:
        raise Rechazo(f'«{nombre}» es demasiado grande para su tipo', 'Hasta 2 MB.')
    with open(ruta, 'rb') as f:
        muestra = f.read(4 * 1024 * 1024)
    if bytes([0]) in muestra:
        raise Rechazo(f'«{nombre}» contiene datos binarios', 'Se esperaba un archivo de texto.')
    if ext in ('kml', 'gpx', 'xml'):
        revisar_xml(muestra, nombre, ext)


def revisar_xml(muestra, nombre, ext):
    """Sin DOCTYPE ni entidades (XXE), sin hojas de estilo ni scripts; la raíz debe ser <kml> o <gpx>."""
    bajo = muestra.lower()
    if b'<!doctype' in bajo or b'<!entity' in bajo:
        raise Rechazo(f'«{nombre}» declara DOCTYPE o entidades', 'No se admiten en KML, GPX ni XML (riesgo XXE).')
    if b'<?xml-stylesheet' in bajo or b'<script' in bajo:
        raise Rechazo(f'«{nombre}» incluye hojas de estilo o scripts', 'No se admiten.')
    if ext in ('kml', 'gpx'):
        cuerpo = _sin_espacios(re.sub(rb'<\?.*?\?>|<!--.*?-->', b'', bajo, flags=re.S))
        raiz = re.match(rb'<([a-z0-9_:.-]+)', cuerpo)
        local = raiz.group(1).split(b':')[-1] if raiz else b''
        if local != ext.encode():
            raise Rechazo(f'«{nombre}» no es {ext.upper()}', f'El elemento raíz debe ser <{ext}>.')


def revisar_zip(ruta, nombre, ext):
    """Bombas ZIP, rutas peligrosas, cifrado, ejecutables y ZIP anidados; en Excel, macros y objetos incrustados.

    Devuelve los nombres de los archivos que contiene.
    """
    try:
        zf = zipfile.ZipFile(ruta)
    except zipfile.BadZipFile:
        raise Rechazo(f'«{nombre}» es un ZIP dañado')
    with zf:
        entradas = zf.infolist()
        if len(entradas) > settings.ZIP_MAX_ENTRADAS:
            raise Rechazo(f'«{nombre}» tiene demasiados archivos', f'Hasta {settings.ZIP_MAX_ENTRADAS}.')
        vistos, total = set(), 0
        comprimido = max(os.path.getsize(ruta), 1)
        for e in entradas:
            n = e.filename
            p = PurePosixPath(n.replace('\\', '/'))
            if n.startswith(('/', '\\')) or re.match(r'^[a-zA-Z]:', n) or '..' in p.parts or _CONTROL.search(n) or _BIDI.search(n):
                raise Rechazo(f'«{nombre}» contiene una ruta peligrosa', _visible(n))
            if e.flag_bits & 0x1:
                raise Rechazo(f'«{nombre}» está cifrado', 'No se admiten ZIP con contraseña.')
            if n.lower() in vistos:
                raise Rechazo(f'«{nombre}» repite nombres de archivo', _visible(n))
            vistos.add(n.lower())
            if e.is_dir():
                continue
            partes = p.name.lower().split('.')
            if any(x in EJECUTABLES for x in partes[1:]):
                raise Rechazo(f'«{nombre}» contiene un programa', _visible(p.name))
            if ext != 'xlsx' and partes[-1] in ('zip', 'kmz', 'rar', '7z', 'gz', 'tar'):
                raise Rechazo(f'«{nombre}» contiene otro archivo comprimido', _visible(p.name))
            total += e.file_size
        if total > settings.ZIP_MAX_DESCOMPRIMIDO_MB * 1024 * 1024 or total / comprimido > settings.ZIP_MAX_PROPORCION:
            raise Rechazo(f'«{nombre}» se descomprime demasiado', 'Parece una bomba ZIP.')
        if ext == 'xlsx':
            if 'xl/workbook.xml' not in vistos:
                raise Rechazo(f'«{nombre}» no es un Excel .xlsx', 'Falta xl/workbook.xml.')
            if any(x.endswith('vbaproject.bin') or '/embeddings/' in x or '/activex/' in x for x in vistos):
                raise Rechazo(f'«{nombre}» contiene macros u objetos incrustados', 'No se admiten.')
        return [e.filename for e in entradas if not e.is_dir()]
