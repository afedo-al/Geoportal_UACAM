"""Lectura de una carga con GDAL/OGR: sistema de referencia, conversión a WGS 84, geometrías y atributos.

Lo usa la tarea `cargas.procesar` en el worker. Todo lo que no se puede leer termina en `Rechazo` con un motivo para la
persona; nada se publica desde aquí.
"""
import datetime
import decimal
import math
import os
import re
import stat
import zipfile

from django.conf import settings
from django.contrib.gis.gdal import CoordTransform, DataSource, GDALException, GDALRaster, OGRGeometry, SpatialReference

from .almacen import Rechazo, revisar_contenido, revisar_zip

WGS84 = 4326
CAPAS_GPX_OMITIDAS = {'route_points', 'track_points'}
MAX_TEXTO = 2000
MAX_CAMPO = 64
_UTM = re.compile(r'^utm(\d{1,2})$')
EXTENSIONES_ZIP = ('.shp', '.geojson', '.json', '.kml', '.gpx', '.gpkg', '.csv')


def srid_declarado(valor):
    """`geo` = WGS 84 geográficas; un número = zona UTM norte WGS 84 (lo que manda la pantalla Carga)."""
    if not valor:
        return None
    valor = str(valor).strip().lower()
    if valor in ('geo', 'wgs84', '4326', 'epsg:4326'):
        return WGS84
    m = re.match(r'^(?:epsg:)?(326\d{2})$', valor)
    if m:
        return int(m.group(1))
    if valor.isdigit() and 1 <= int(valor) <= 60:
        return 32600 + int(valor)
    m = _UTM.match(valor)
    if m and 1 <= int(m.group(1)) <= 60:
        return 32600 + int(m.group(1))
    raise Rechazo('Sistema de referencia declarado no válido', str(valor)[:40])


def _valor(v):
    if v is None or isinstance(v, bool) or isinstance(v, int):
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, decimal.Decimal):
        f = float(v)
        return f if math.isfinite(f) else None
    if isinstance(v, (datetime.date, datetime.datetime, datetime.time)):
        return v.isoformat()
    if isinstance(v, bytes):
        return None
    texto = str(v)
    return texto[:MAX_TEXTO]


class Lector:
    """Acumula el reporte mientras se leen las entidades."""

    def __init__(self, carga, carpeta, guardar):
        self.carga = carga
        self.carpeta = carpeta
        self.guardar = guardar          # guardar(geos, propiedades)
        self.revision = []
        self.n = 0
        self.invalidas = 0
        self.vacias = 0
        self.descartadas = 0
        self.tipos = set()
        self.campos = []
        self.extent = None
        self.crs_origen = ''

    # ---------------- entrada ----------------
    def ruta(self, ext):
        return str(self.carpeta / f'capa.{ext}')

    def fuente(self):
        """Ruta que GDAL debe abrir y formato efectivo (dentro de un ZIP, el del archivo que contiene)."""
        formato = self.carga.formato
        if formato == 'shapefile':
            return self.ruta('shp'), 'shapefile'
        if formato in ('zip', 'kmz'):
            ext = 'zip' if formato == 'zip' else 'kmz'
            nombres = revisar_zip(self.ruta(ext), f'capa.{ext}', ext)
            buscadas = ('.kml',) if formato == 'kmz' else EXTENSIONES_ZIP
            candidatos = [n for n in nombres if n.lower().endswith(buscadas) and not os.path.basename(n).startswith(('.', '__MACOSX'))
                          and '__MACOSX' not in n]
            if not candidatos:
                raise Rechazo('El ZIP no contiene datos geográficos', 'Se buscó un .shp, .geojson, .kml, .gpx, .gpkg o .csv.')
            if len(candidatos) > 1 and formato == 'zip':
                raise Rechazo('El ZIP contiene más de una capa', ', '.join(os.path.basename(c) for c in candidatos[:5]) + '. Envía una capa por ZIP.')
            interno = candidatos[0]
            if formato == 'zip' and interno.lower().endswith('.shp'):
                if self._componentes_aparte():
                    return self._shapefile_mixto(interno), 'shapefile'
                # GDAL abre un .shp aunque le falte la tabla de atributos; como en la interfaz, se exigen .shx y .dbf
                en_zip = {n.lower() for n in nombres}
                faltan = [e for e in ('shx', 'dbf') if f'{interno[:-4]}.{e}'.lower() not in en_zip]
                if faltan:
                    raise Rechazo('Al Shapefile le faltan componentes', ', '.join(f'.{e}' for e in faltan) + ' (no están en el ZIP).')
            efectivo = {'.shp': 'shapefile', '.geojson': 'geojson', '.json': 'geojson', '.kml': 'kml', '.gpx': 'gpx', '.gpkg': 'gpkg',
                        '.csv': 'csv'}[os.path.splitext(interno.lower())[1]]
            return f'/vsizip/{self.ruta(ext)}/{interno}', efectivo
        ext = {'geojson': 'geojson' if (self.carpeta / 'capa.geojson').exists() else 'json', 'kml': 'kml', 'gpx': 'gpx',
               'gpkg': 'gpkg', 'csv': 'csv', 'xlsx': 'xlsx'}[formato]
        return self.ruta(ext), formato

    COMPONENTES_SHP = ('shp', 'shx', 'dbf', 'prj', 'cpg')

    def _componentes_aparte(self):
        return any((self.carpeta / f'capa.{e}').exists() for e in ('shx', 'dbf', 'prj', 'cpg'))

    def _shapefile_mixto(self, interno):
        """Un ZIP con un Shapefile incompleto más los componentes que la persona añadió aparte: se sacan del ZIP
        los que faltan (con nombres fijos, nunca los del ZIP) y se lee el conjunto como un Shapefile suelto."""
        raiz = interno[:-4]
        with zipfile.ZipFile(self.ruta('zip')) as zf:
            nombres = {n.lower(): n for n in zf.namelist()}
            for ext in self.COMPONENTES_SHP:
                destino = self.carpeta / f'capa.{ext}'
                miembro = nombres.get(f'{raiz}.{ext}'.lower())
                if destino.exists() or not miembro:
                    continue
                with zf.open(miembro) as origen, open(destino, 'xb') as salida:
                    while True:
                        trozo = origen.read(1024 * 1024)
                        if not trozo:
                            break
                        salida.write(trozo)
                os.chmod(destino, stat.S_IRUSR | stat.S_IWUSR)
                revisar_contenido(destino, ext, os.path.basename(miembro))
        faltan = [e for e in ('shx', 'dbf') if not (self.carpeta / f'capa.{e}').exists()]
        if faltan:
            raise Rechazo('Al Shapefile le faltan componentes', ', '.join(f'.{e}' for e in faltan) + ' (ni en el ZIP ni aparte).')
        return self.ruta('shp')

    # ---------------- lectura ----------------
    def leer(self):
        if self.carga.formato == 'geotiff':
            return self._raster()
        ruta, efectivo = self.fuente()
        try:
            ds = DataSource(ruta)
        except GDALException:
            raise Rechazo('GDAL no pudo abrir el archivo', 'El archivo está dañado o no corresponde a su formato.')
        capas = [ds[i] for i in range(ds.layer_count) if not (efectivo == 'gpx' and ds[i].name in CAPAS_GPX_OMITIDAS)]
        capas = [c for c in capas if len(c)]
        if not capas:
            raise Rechazo('El archivo no tiene entidades', 'No se encontró ninguna geometría para mostrar.')
        total = sum(len(c) for c in capas)
        if total > settings.CARGA_MAX_ENTIDADES:
            raise Rechazo('La capa tiene demasiadas entidades', f'{total:,} entidades; el máximo es {settings.CARGA_MAX_ENTIDADES:,}.'.replace(',', ' '))
        if len(capas) > 1:
            self.revision.append(['info', f'{len(capas)} capas en el archivo', ', '.join(c.name for c in capas[:10]) + '. Se reúnen en una sola.'])
        tabla = efectivo in ('csv', 'xlsx')
        for capa in capas:
            if tabla:
                self._tabla(capa)
            else:
                self._vectorial(capa, efectivo)
        self._cerrar()

    def _origen(self, capa, efectivo):
        """Sistema de referencia de la capa: el del archivo, el declarado o, solo si las coordenadas lo permiten, WGS 84."""
        srs = capa.srs
        declarado = srid_declarado(self.carga.crs_declarado)
        if srs is None and declarado:
            self.revision.append(['info', 'Sistema de referencia declarado', f'EPSG:{declarado}, indicado al cargar.'])
            return SpatialReference(declarado)
        if srs is None:
            e = capa.extent
            if -180 <= e.min_x <= e.max_x <= 180 and -90 <= e.min_y <= e.max_y <= 90:
                self.revision.append(['warn', 'Sin sistema de referencia', 'Las coordenadas parecen grados; se tomaron como WGS 84.'])
                return SpatialReference(WGS84)
            raise Rechazo('Falta el sistema de referencia', 'Agrega el .prj o indica el sistema al cargar. Nunca se deduce el datum por la zona.')
        return srs

    def _transformacion(self, srs):
        nombre = srs.name or 'desconocido'
        codigo = srs.srid
        self.crs_origen = f'EPSG:{codigo} · {nombre}' if codigo else nombre
        if codigo == WGS84:
            return None
        try:
            return CoordTransform(srs, SpatialReference(WGS84))
        except GDALException:
            raise Rechazo('No se puede convertir a WGS 84', f'Sistema de referencia: {nombre[:80]}.')

    def _vectorial(self, capa, efectivo):
        srs = self._origen(capa, efectivo)
        ct = self._transformacion(srs)
        if not self.campos:
            self.campos = [c[:MAX_CAMPO] for c in capa.fields]
        nombres = capa.fields
        for feat in capa:
            try:
                geom = feat.geom
            except GDALException:
                geom = None
            if geom is None:
                self.vacias += 1
                continue
            props = {}
            for nombre in nombres:
                try:
                    props[nombre[:MAX_CAMPO]] = _valor(feat.get(nombre))
                except (GDALException, ValueError, TypeError):
                    props[nombre[:MAX_CAMPO]] = None
            self._agregar(geom, ct, props)

    def _tabla(self, capa):
        """CSV o Excel: los puntos salen de las columnas X e Y que confirmó la persona."""
        mapeo = self.carga.mapeo
        if not isinstance(mapeo, dict) or not isinstance(mapeo.get('x'), int) or not isinstance(mapeo.get('y'), int):
            raise Rechazo('Faltan las columnas de coordenadas', 'Confirma en la pantalla Carga qué columnas son X e Y.')
        nombres = capa.fields
        xi, yi = mapeo['x'], mapeo['y']
        if not (0 <= xi < len(nombres) and 0 <= yi < len(nombres)) or xi == yi:
            raise Rechazo('Las columnas de coordenadas no existen', f'La tabla tiene {len(nombres)} columnas.')
        srid = srid_declarado(mapeo.get('crs') or 'geo')
        srs = SpatialReference(srid)
        ct = self._transformacion(srs)
        self.campos = [c[:MAX_CAMPO] for i, c in enumerate(nombres) if i not in (xi, yi)]
        malas = 0
        for feat in capa:
            fila = {}
            for nombre in nombres:
                try:
                    fila[nombre] = feat.get(nombre)
                except (GDALException, ValueError, TypeError):
                    fila[nombre] = None
            try:
                x = float(str(fila[nombres[xi]]).strip().replace(',', '.'))
                y = float(str(fila[nombres[yi]]).strip().replace(',', '.'))
                if not (math.isfinite(x) and math.isfinite(y)):
                    raise ValueError
            except (TypeError, ValueError):
                malas += 1
                continue
            props = {}
            for i, nombre in enumerate(nombres):
                if i in (xi, yi):
                    continue
                valor = _valor(fila[nombre])
                if isinstance(valor, str) and valor[:1] in ('=', '+', '-', '@') and not re.match(r'^[-+]?\d', valor):
                    valor = "'" + valor            # celda que parece fórmula: se guarda como texto
                props[nombre[:MAX_CAMPO]] = valor
            self._agregar(OGRGeometry(f'POINT ({x!r} {y!r})', srs), ct, props)
        if malas:
            self.revision.append(['warn', f'{malas:,} filas sin coordenadas válidas'.replace(',', ' '), 'Se omitieron.'])

    def _agregar(self, geom, ct, props):
        try:
            if hasattr(geom, 'set_3d'):
                geom.set_3d(False)
                geom.set_measured(False)
            else:
                geom.coord_dim = 2
            if ct is not None:
                geom.transform(ct)
            g = geom.geos
        except (GDALException, ValueError, TypeError):
            self.descartadas += 1
            return
        if g.empty:
            self.vacias += 1
            return
        g.srid = WGS84
        if not g.valid:
            self.invalidas += 1
            g = g.make_valid()
            if g.empty:
                self.descartadas += 1
                return
        xmin, ymin, xmax, ymax = g.extent
        if not (-180 <= xmin <= xmax <= 180 and -90 <= ymin <= ymax <= 90):
            raise Rechazo('Coordenadas fuera del mundo', 'Después de convertir a WGS 84 hay coordenadas imposibles; revisa el sistema de referencia.')
        self.extent = (xmin, ymin, xmax, ymax) if self.extent is None else (
            min(self.extent[0], xmin), min(self.extent[1], ymin), max(self.extent[2], xmax), max(self.extent[3], ymax))
        self.tipos.add(g.geom_type)
        self.n += 1
        self.guardar(g, props)

    def _raster(self):
        try:
            r = GDALRaster(self.ruta('tif') if (self.carpeta / 'capa.tif').exists() else self.ruta('tiff'))
        except GDALException:
            raise Rechazo('GDAL no pudo abrir el GeoTIFF', 'El archivo está dañado.')
        if r.srs is None:
            raise Rechazo('El GeoTIFF no está georreferenciado', 'No declara sistema de referencia.')
        ct = self._transformacion(r.srs)
        xmin, ymin, xmax, ymax = r.extent
        caja = OGRGeometry.from_bbox((xmin, ymin, xmax, ymax))
        caja.srs = r.srs
        if ct is not None:
            caja.transform(ct)
        self.extent = caja.extent
        self.revision.append(['ok', 'GeoTIFF georreferenciado', f'{r.width} × {r.height} píxeles · {len(r.bands)} bandas · {self.crs_origen}.'])
        self.revision.append(['info', 'Sin vista previa vectorial', 'Los rásteres se muestran cuando se publiquen.'])
        self.tipos.add('Raster')

    def _cerrar(self):
        if not self.n:
            raise Rechazo('No quedó ninguna geometría válida', 'Revisa el archivo y el sistema de referencia.')
        cantidad = f'{self.n:,}'.replace(',', ' ')
        self.revision.append(['ok', 'Lectura con GDAL', f'{cantidad} entidades · {", ".join(sorted(self.tipos))}.'])
        if self.crs_origen:
            self.revision.append(['ok', 'Sistema de referencia', f'{self.crs_origen} → WGS 84 (EPSG:4326).'])
        if self.invalidas:
            self.revision.append(['warn', f'{self.invalidas} geometrías inválidas reparadas', 'Se corrigieron con make_valid (autointersecciones, anillos mal cerrados).'])
        if self.vacias:
            self.revision.append(['warn', f'{self.vacias} entidades sin geometría', 'Se omitieron.'])
        if self.descartadas:
            self.revision.append(['warn', f'{self.descartadas} geometrías no se pudieron convertir', 'Se omitieron (por ejemplo, curvas no admitidas).'])
