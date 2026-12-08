import io
import json
import os
import socket
import socketserver
import stat
import subprocess
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from config import celery_app
from cuentas.models import ADMIN
from nucleo.models import RegistroBitacora
from nucleo.pruebas import ClienteApi, cliente_de

from . import antivirus
from .almacen import carpeta_de
from .models import EN_REVISION, REQUIERE_CORRECCION, Carga, Entidad

ESTUDIO = {'sTitle': 'Cuerpos de agua', 'sTheme': 'Hidrología', 'sDate': '2026', 'sResp': 'Equipo CEDESU',
           'sLic': 'CC BY 4.0', 'sAccess': 'Interna'}
# Firma de prueba estándar EICAR (inofensiva; todos los antivirus la detectan). Se arma por partes.
EICAR = ('X5O!P%@AP[4\\PZX54(P^)7CC)7}$' + 'EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*').encode()


def geojson(features=None):
    features = features or [
        {'type': 'Feature', 'properties': {'nombre': 'Laguna', 'area': 12.5},
         'geometry': {'type': 'Polygon', 'coordinates': [[[-90.6, 19.8], [-90.5, 19.8], [-90.5, 19.9], [-90.6, 19.9], [-90.6, 19.8]]]}},
        {'type': 'Feature', 'properties': {'nombre': 'Pozo', 'area': None}, 'geometry': {'type': 'Point', 'coordinates': [-90.55, 19.85]}},
    ]
    return json.dumps({'type': 'FeatureCollection', 'features': features}).encode()


def archivo(nombre, contenido, tipo='application/octet-stream'):
    return SimpleUploadedFile(nombre, contenido, content_type=tipo)


def ogr2ogr(origen, destino, *opciones):
    subprocess.run(['ogr2ogr', *opciones, str(destino), str(origen)], check=True, capture_output=True, timeout=60)


class ClamdFalso(socketserver.ThreadingTCPServer):
    """Imita a clamd: PING → PONG; INSTREAM → OK, o FOUND si el contenido trae la firma EICAR."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(self):
        super().__init__(('127.0.0.1', 0), self.Manejador)

    class Manejador(socketserver.BaseRequestHandler):
        def handle(self):
            orden = b''
            while not orden.endswith(bytes([0])):
                orden += self.request.recv(1)
            if orden == b'zPING' + bytes([0]):
                self.request.sendall(b'PONG' + bytes([0]))
                return
            datos = b''
            while True:
                n = int.from_bytes(self._leer(4), 'big')
                if not n:
                    break
                datos += self._leer(n)
            respuesta = b'stream: Eicar-Test-Signature FOUND' if EICAR in datos else b'stream: OK'
            self.request.sendall(respuesta + bytes([0]))

        def _leer(self, n):
            datos = b''
            while len(datos) < n:
                trozo = self.request.recv(n - len(datos))
                if not trozo:
                    raise ConnectionError
                datos += trozo
            return datos


class CargasBase(TestCase):
    clamd = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.clamd = ClamdFalso()
        threading.Thread(target=cls.clamd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.clamd.shutdown()
        cls.clamd.server_close()
        super().tearDownClass()

    def setUp(self):
        self._carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(self._carpeta.cleanup)
        self.datos = Path(self._carpeta.name)
        configuracion = override_settings(DATA_DIR=self.datos, CLAMAV_HOST='127.0.0.1', CLAMAV_PORT=self.clamd.server_address[1])
        configuracion.enable()
        self.addCleanup(configuracion.disable)
        # Las tareas corren aquí mismo aunque haya Redis (en Compose y en la integración continua sí lo hay).
        anterior = celery_app.conf.task_always_eager
        celery_app.conf.task_always_eager = True
        self.addCleanup(setattr, celery_app.conf, 'task_always_eager', anterior)
        self.ana = cliente_de('ana')

    def enviar(self, archivos, cliente=None, procesar=True, **campos):
        cliente = cliente or self.ana
        datos = {'capa': 'Cuerpos de agua', 'estudio': json.dumps(campos.pop('estudio', ESTUDIO)), **campos}
        datos['archivos'] = archivos if isinstance(archivos, list) else [archivos]
        with self.captureOnCommitCallbacks(execute=procesar):
            r = cliente.http.post('/api/cargas/', data=datos, **cliente._extra())
        return r

    def detalle(self, id, cliente=None):
        return (cliente or self.ana).get(f'/api/cargas/{id}').json()

    def tmp(self, nombre):
        return self.datos / nombre

    def assertRechazo(self, r, texto):
        self.assertEqual(r.status_code, 201, r.content)
        d = self.detalle(r.json()['id'])
        self.assertEqual(d['estado'], REQUIERE_CORRECCION, d['revision'])
        errores = [c for c in d['revision'] if c[0] == 'err']
        self.assertTrue(errores and texto.lower() in (errores[-1][1] + ' ' + errores[-1][2]).lower(), errores)
        self.assertEqual(Entidad.objects.filter(carga_id=d['id']).count(), 0)
        return d


class RecepcionTest(CargasBase):
    def test_sin_sesion_y_sin_cabecera(self):
        anonimo = ClienteApi()
        self.assertEqual(anonimo.get('/api/cargas').status_code, 401)
        r = anonimo.http.post('/api/cargas/', data={'capa': 'x'}, **anonimo._extra())
        self.assertEqual(r.status_code, 401)
        self.assertIn('detalle', r.json())
        sin_cabecera = ClienteApi(ajax=False)
        sin_cabecera.http.cookies = self.ana.http.cookies
        r = sin_cabecera.http.post('/api/cargas/', data={'capa': 'x'}, **sin_cabecera._extra())
        self.assertEqual(r.status_code, 403)

    def test_metodo_no_permitido_responde_en_json(self):
        r = self.ana.delete('/api/cargas')
        self.assertEqual(r.status_code, 405)
        self.assertEqual(r.json(), {'detalle': 'Método no permitido.'})

    def test_geojson_valido_queda_en_revision(self):
        r = self.enviar(archivo('agua.geojson', geojson()))
        self.assertEqual(r.status_code, 201, r.content)
        cuerpo = r.json()
        self.assertEqual(set(cuerpo), {'id', 'estado', 'estadoTexto', 'revision', 'layerKey', 'version'})
        self.assertRegex(cuerpo['id'], r'^C-[0-9a-f]{12}$')
        # La revisión automática corre después de responder: la respuesta dice «recibida» y la interfaz consulta luego.
        self.assertEqual((cuerpo['estado'], cuerpo['estadoTexto'], cuerpo['layerKey'], cuerpo['version']),
                         ('recibida', 'Recibida', 'cuerpos-de-agua', 1))
        d = self.detalle(cuerpo['id'])
        self.assertEqual((d['estado'], d['estadoTexto']), (EN_REVISION, 'En revisión'))
        self.assertEqual((d['entidades'], d['tieneGeometria'], d['formato'], d['autor']), (2, True, 'geojson', 'ana'))
        self.assertEqual(d['bbox'], [19.8, 19.9, -90.6, -90.5])
        self.assertEqual(sorted(d['geometrias']), ['Point', 'Polygon'])
        self.assertEqual(d['atributos'], ['nombre', 'area'])
        self.assertEqual(d['archivos'][0]['nombre'], 'agua.geojson')
        self.assertEqual(d['archivos'][0]['antivirus'], antivirus.LIMPIO)
        self.assertEqual([h['accion'] for h in d['historial']], ['carga_recibida', 'carga_en_revision'])
        self.assertIn(['ok', 'Antivirus', 'ClamAV no encontró amenazas en 1 archivos.'], d['revision'])
        self.assertEqual(d['transiciones'], [])
        self.assertTrue(RegistroBitacora.objects.filter(evento='carga_recibida', detalle__carga=d['id']).exists())

    def test_los_originales_quedan_en_cuarentena_privada(self):
        r = self.enviar(archivo('../../etc/agua.geojson', geojson()))
        carpeta = carpeta_de(r.json()['id'])
        self.assertEqual(self.detalle(r.json()['id'])['archivos'][0]['nombre'], 'agua.geojson')   # Django quita la ruta
        self.assertEqual(sorted(p.name for p in carpeta.iterdir()), ['capa.geojson'])
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(carpeta.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((carpeta / 'capa.geojson').stat().st_mode), 0o600)

    def test_ficha_incompleta_o_con_valores_fuera_de_lista(self):
        r = self.enviar(archivo('agua.geojson', geojson()), estudio={**ESTUDIO, 'sTheme': 'Astronomía', 'sResp': ''})
        self.assertEqual(r.status_code, 422)
        self.assertIn('sTheme', r.json()['detalle'])
        self.assertIn('sResp', r.json()['detalle'])
        self.assertEqual(Carga.objects.count(), 0)
        self.assertFalse((self.datos / 'cuarentena').exists() and any((self.datos / 'cuarentena').iterdir()))

    def test_nombres_y_formatos_no_admitidos(self):
        for nombre in ['datos.exe', 'datos.php.geojson', 'mapa.docx', '.oculto.geojson', 'a‮gpj.exe.geojson']:
            r = self.enviar(archivo(nombre, geojson()))
            self.assertEqual(r.status_code, 422, nombre)
        self.assertEqual(Carga.objects.count(), 0)

    def test_combinaciones_de_archivos(self):
        self.assertEqual(self.enviar([]).status_code, 422)
        self.assertEqual(self.enviar([archivo('a.geojson', geojson()), archivo('b.kml', b'<kml/>')]).status_code, 422)
        r = self.enviar([archivo('a.shp', b'x' * 100), archivo('a.shx', b'x' * 100)])
        self.assertEqual(r.status_code, 422)
        self.assertIn('.dbf', r.json()['detalle'])
        self.assertEqual(self.enviar([archivo('a.geojson', geojson()), archivo('a.prj', b'GEOGCS[]')]).status_code, 422)
        self.assertEqual(self.enviar(archivo('vacio.geojson', b'')).status_code, 422)

    def test_huella_que_no_coincide(self):
        r = self.enviar(archivo('agua.geojson', geojson()), sha256='0' * 64)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(Carga.objects.count(), 0)
        self.assertEqual(list((self.datos / 'cuarentena').iterdir()), [])

    def test_huella_que_coincide(self):
        import hashlib
        contenido = geojson()
        r = self.enviar(archivo('agua.geojson', contenido), sha256=hashlib.sha256(contenido).hexdigest())
        self.assertEqual(r.status_code, 201)

    @override_settings(CARGA_ARCHIVO_MAX_MB=0)
    def test_limite_de_tamano(self):
        self.assertEqual(self.enviar(archivo('agua.geojson', geojson())).status_code, 413)

    def test_tabla_sin_mapeo(self):
        r = self.enviar(archivo('puntos.csv', b'x,y\n1,2\n'))
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()['campos'], ['mapeo'])

    def test_versiones_y_capa_nueva(self):
        a = self.enviar(archivo('agua.geojson', geojson())).json()
        b = self.enviar(archivo('agua.geojson', geojson()), capa='Cuerpos de Agua').json()
        c = self.enviar(archivo('agua.geojson', geojson()), modo='nueva').json()
        self.assertEqual([(x['layerKey'], x['version']) for x in (a, b, c)],
                         [('cuerpos-de-agua', 1), ('cuerpos-de-agua', 2), ('cuerpos-de-agua-2', 1)])

    def test_quien_ve_cada_carga(self):
        propia = self.enviar(archivo('agua.geojson', geojson())).json()['id']
        luis = cliente_de('luis')
        ajena = self.enviar(archivo('agua.geojson', geojson()), cliente=luis).json()['id']
        self.assertEqual([c['id'] for c in self.ana.get('/api/cargas').json()['cargas']], [propia])
        self.assertEqual(self.ana.get(f'/api/cargas/{ajena}').status_code, 404)
        self.assertEqual(self.ana.get(f'/api/cargas/{ajena}/geojson').status_code, 404)
        admin = cliente_de('admin', rol=ADMIN)
        self.assertEqual(sorted(c['id'] for c in admin.get('/api/cargas').json()['cargas']), sorted([propia, ajena]))

    def test_lista_con_totales_y_filtro(self):
        self.enviar(archivo('agua.geojson', geojson()))
        self.enviar(archivo('agua.geojson', b'{"type": "FeatureCollection", "features": []}'))
        cuerpo = self.ana.get('/api/cargas').json()
        self.assertEqual((cuerpo['totales']['en_revision'], cuerpo['totales']['requiere_correccion'], cuerpo['totales']['publicada']), (1, 1, 0))
        self.assertEqual(len(self.ana.get('/api/cargas?estado=en_revision').json()['cargas']), 1)
        self.assertEqual(self.ana.get('/api/cargas?estado=inventado').status_code, 422)
        self.assertEqual(self.ana.get('/api/cargas/no-existe').status_code, 404)

    def test_vista_previa(self):
        id = self.enviar(archivo('agua.geojson', geojson())).json()['id']
        r = self.ana.get(f'/api/cargas/{id}/geojson')
        self.assertEqual(r.status_code, 200)
        fc = json.loads(r.content)
        self.assertEqual((fc['type'], fc['truncada'], len(fc['features'])), ('FeatureCollection', False, 2))
        self.assertEqual(fc['features'][0]['properties'], {'nombre': 'Laguna', 'area': 12.5})
        self.assertEqual(fc['features'][1]['geometry'], {'type': 'Point', 'coordinates': [-90.55, 19.85]})


class FormatosTest(CargasBase):
    def utm(self, salida, formato, *extra):
        # Solo puntos: un Shapefile no admite puntos y polígonos en la misma capa.
        origen = self.tmp('origen.geojson')
        origen.write_bytes(geojson([
            {'type': 'Feature', 'properties': {'nombre': 'Pozo'}, 'geometry': {'type': 'Point', 'coordinates': [-90.55, 19.85]}},
            {'type': 'Feature', 'properties': {'nombre': 'Noria'}, 'geometry': {'type': 'Point', 'coordinates': [-90.5, 19.9]}},
        ]))
        ogr2ogr(origen, salida, '-f', formato, '-s_srs', 'EPSG:4326', '-t_srs', 'EPSG:32615', *extra)

    def partes_shp(self, sin_prj=False):
        self.utm(self.tmp('agua.shp'), 'ESRI Shapefile')
        exts = ['shp', 'shx', 'dbf'] + ([] if sin_prj else ['prj'])
        return [archivo(f'agua.{e}', self.tmp(f'agua.{e}').read_bytes()) for e in exts]

    def assertCerca(self, id, lon=-90.55, lat=19.85):
        p = Entidad.objects.get(carga_id=id, geom__geom_type='POINT') if False else \
            [e for e in Entidad.objects.filter(carga_id=id) if e.geom.geom_type == 'Point'][0]
        self.assertAlmostEqual(p.geom.x, lon, places=6)
        self.assertAlmostEqual(p.geom.y, lat, places=6)

    def test_shapefile_en_utm_se_convierte_a_wgs84(self):
        r = self.enviar(self.partes_shp())
        d = self.detalle(r.json()['id'])
        self.assertEqual(d['estado'], EN_REVISION, d['revision'])
        self.assertIn('32615', d['crs'])
        self.assertCerca(d['id'])

    def test_shapefile_sin_prj_con_sistema_declarado(self):
        r = self.enviar(self.partes_shp(sin_prj=True), crs='15')
        d = self.detalle(r.json()['id'])
        self.assertEqual(d['estado'], EN_REVISION, d['revision'])
        self.assertCerca(d['id'])

    def test_shapefile_sin_prj_ni_sistema_declarado(self):
        self.assertRechazo(self.enviar(self.partes_shp(sin_prj=True)), 'sistema de referencia')

    def test_zip_con_shapefile(self):
        self.utm(self.tmp('agua.shp'), 'ESRI Shapefile')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            for e in ('shp', 'shx', 'dbf', 'prj'):
                z.write(self.tmp(f'agua.{e}'), f'agua/agua.{e}')
        d = self.detalle(self.enviar(archivo('agua.zip', buf.getvalue())).json()['id'])
        self.assertEqual(d['estado'], EN_REVISION, d['revision'])
        self.assertCerca(d['id'])

    def zip_con(self, entradas):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            for nombre, contenido in entradas:
                z.writestr(nombre, contenido)
        return archivo('datos.zip', buf.getvalue())

    def test_zip_peligrosos(self):
        self.assertRechazo(self.enviar(self.zip_con([('../fuera.geojson', geojson())])), 'ruta peligrosa')
        self.assertRechazo(self.enviar(self.zip_con([('a.geojson', geojson()), ('b.exe', b'MZ')])), 'programa')
        self.assertRechazo(self.enviar(self.zip_con([('a.geojson', geojson()), ('otro.zip', b'PK')])), 'comprimido')
        self.assertRechazo(self.enviar(self.zip_con([('bomba.geojson', b' ' * 5_000_000)])), 'bomba')
        self.assertRechazo(self.enviar(self.zip_con([('leeme.txt', b'hola')])), 'no contiene datos')

    def test_kml_y_xxe(self):
        kml = (b'<?xml version="1.0"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>Pozo</name>'
               b'<Point><coordinates>-90.55,19.85,0</coordinates></Point></Placemark></Document></kml>')
        d = self.detalle(self.enviar(archivo('pozo.kml', kml)).json()['id'])
        self.assertEqual((d['estado'], d['entidades']), (EN_REVISION, 1), d['revision'])
        xxe = b'<?xml version="1.0"?><!DOCTYPE kml [<!ENTITY x SYSTEM "file:///etc/passwd">]><kml>&x;</kml>'
        self.assertRechazo(self.enviar(archivo('xxe.kml', xxe)), 'doctype')
        self.assertRechazo(self.enviar(archivo('falso.kml', b'<gpx></gpx>')), 'raíz')

    def test_gpx(self):
        gpx = (b'<?xml version="1.0"?><gpx version="1.1" creator="prueba" xmlns="http://www.topografix.com/GPX/1/1">'
               b'<wpt lat="19.85" lon="-90.55"><name>Pozo</name></wpt>'
               b'<trk><name>Ruta</name><trkseg><trkpt lat="19.8" lon="-90.6"/><trkpt lat="19.9" lon="-90.5"/></trkseg></trk></gpx>')
        d = self.detalle(self.enviar(archivo('ruta.gpx', gpx)).json()['id'])
        self.assertEqual(d['estado'], EN_REVISION, d['revision'])
        self.assertEqual(d['entidades'], 2)          # el punto y el recorrido; los track_points no se duplican

    def test_csv_con_columnas_utm(self):
        csv = b'nombre,este,norte,nota\nPozo,212500,2197000,=HYPERLINK("x")\nSin coordenadas,,,\n'
        r = self.enviar(archivo('pozos.csv', csv), mapeo=json.dumps({'x': 1, 'y': 2, 'crs': 'utm16'}))
        d = self.detalle(r.json()['id'])
        self.assertEqual((d['estado'], d['entidades']), (EN_REVISION, 1), d['revision'])
        e = Entidad.objects.get(carga_id=d['id'])
        self.assertAlmostEqual(e.geom.x, -89.745, places=3)    # 212 500 E, 2 197 000 N en UTM 16N
        self.assertAlmostEqual(e.geom.y, 19.848, places=3)
        self.assertEqual(e.propiedades, {'nombre': 'Pozo', 'nota': '\'=HYPERLINK("x")'})
        self.assertTrue(any('sin coordenadas' in c[1] for c in d['revision']))

    def test_geopackage_y_excel(self):
        self.utm(self.tmp('agua.gpkg'), 'GPKG')
        d = self.detalle(self.enviar(archivo('agua.gpkg', self.tmp('agua.gpkg').read_bytes())).json()['id'])
        self.assertEqual(d['estado'], EN_REVISION, d['revision'])
        self.assertCerca(d['id'])
        self.tmp('tabla.csv').write_text('nombre,lon,lat\nPozo,-90.55,19.85\n', encoding='utf-8')
        ogr2ogr(self.tmp('tabla.csv'), self.tmp('tabla.xlsx'), '-f', 'XLSX')
        r = self.enviar(archivo('tabla.xlsx', self.tmp('tabla.xlsx').read_bytes()), mapeo=json.dumps({'x': 1, 'y': 2, 'crs': 'wgs84'}))
        d = self.detalle(r.json()['id'])
        self.assertEqual((d['estado'], d['entidades']), (EN_REVISION, 1), d['revision'])
        self.assertCerca(d['id'])

    def test_geotiff(self):
        from django.contrib.gis.gdal import GDALRaster
        GDALRaster({'driver': 'GTiff', 'name': str(self.tmp('dem.tif')), 'width': 10, 'height': 10, 'srid': 32615,
                    'origin': [800000, 2200000], 'scale': [100, -100], 'bands': [{'data': list(range(100))}]})
        d = self.detalle(self.enviar(archivo('dem.tif', self.tmp('dem.tif').read_bytes())).json()['id'])
        self.assertEqual((d['estado'], d['entidades'], d['tieneGeometria']), (EN_REVISION, 0, False), d['revision'])
        self.assertIsNotNone(d['bbox'])
        self.assertEqual(self.ana.get(f'/api/cargas/{d["id"]}/geojson').status_code, 404)

    def test_geometria_invalida_se_repara(self):
        moño = {'type': 'Feature', 'properties': {}, 'geometry': {'type': 'Polygon', 'coordinates': [
            [[-90.6, 19.8], [-90.5, 19.9], [-90.5, 19.8], [-90.6, 19.9], [-90.6, 19.8]]]}}
        d = self.detalle(self.enviar(archivo('agua.geojson', geojson([moño]))).json()['id'])
        self.assertEqual(d['estado'], EN_REVISION, d['revision'])
        self.assertTrue(any('reparada' in c[1] for c in d['revision']))
        self.assertTrue(Entidad.objects.get(carga_id=d['id']).geom.valid)

    def test_contenido_que_no_corresponde(self):
        self.assertRechazo(self.enviar(archivo('agua.geojson', b'MZ' + b'\x00' * 100)), 'programa')
        self.assertRechazo(self.enviar(archivo('agua.gpkg', b'SQLite format 3\x00' + b'\x00' * 200)), 'geopackage')
        self.assertRechazo(self.enviar(archivo('agua.geojson', b'<html><script>alert(1)</script>')), 'html')
        self.assertRechazo(self.enviar(archivo('agua.geojson', b'{"type": "FeatureCollection", "features": [}')), 'gdal')

    def test_coordenadas_imposibles(self):
        fuera = {'type': 'Feature', 'properties': {}, 'geometry': {'type': 'Point', 'coordinates': [500, 19]}}
        self.assertRechazo(self.enviar(archivo('agua.geojson', geojson([fuera]))), 'fuera del mundo')


class AntivirusTest(CargasBase):
    def test_archivo_infectado(self):
        d = self.assertRechazo(self.enviar(archivo('agua.geojson', EICAR)), 'clamav encontró')
        self.assertEqual(d['archivos'][0]['antivirus'], 'Eicar-Test-Signature')
        self.assertFalse(carpeta_de(d['id']).exists())          # lo infectado no se queda en disco

    def test_sin_antivirus_configurado(self):
        with override_settings(CLAMAV_HOST=None):
            d = self.detalle(self.enviar(archivo('agua.geojson', geojson())).json()['id'])
        self.assertEqual(d['estado'], EN_REVISION)
        self.assertEqual(d['archivos'][0]['antivirus'], antivirus.SIN_ESCANEAR)
        self.assertTrue(any(c[0] == 'warn' and 'Antivirus' in c[1] for c in d['revision']))

    def test_antivirus_caido(self):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            libre = s.getsockname()[1]
        with override_settings(CLAMAV_PORT=libre, CLAMAV_TIMEOUT_S=1):
            d = self.assertRechazo(self.enviar(archivo('agua.geojson', geojson())), 'antivirus')
        self.assertTrue(carpeta_de(d['id']).exists())             # no es culpa del archivo: se conserva

    def test_el_cliente_habla_con_clamd(self):
        self.assertTrue(antivirus.ping())

    def test_sin_clamav_el_chequeo_de_despliegue_avisa(self):
        from nucleo.checks import antivirus as chequeo
        with override_settings(CLAMAV_HOST=None):
            self.assertEqual([a.id for a in chequeo(None)], ['nucleo.W002'])
        self.assertEqual(chequeo(None), [])


@unittest.skipUnless(os.environ.get('GEOPORTAL_CLAMAV_HOST'), 'Sin GEOPORTAL_CLAMAV_HOST no hay ClamAV real.')
class ClamAVRealTest(TestCase):
    """Con el ClamAV de docker-compose: detecta la firma EICAR y deja pasar un archivo limpio."""

    def setUp(self):
        configuracion = override_settings(CLAMAV_HOST=os.environ['GEOPORTAL_CLAMAV_HOST'])
        configuracion.enable()
        self.addCleanup(configuracion.disable)
        try:
            if not antivirus.ping():
                self.skipTest('ClamAV no responde todavía.')
        except antivirus.AntivirusNoDisponible:
            self.skipTest('ClamAV no responde todavía (descargando firmas).')

    def test_eicar_y_limpio(self):
        with tempfile.TemporaryDirectory() as d:
            malo, bueno = Path(d) / 'malo', Path(d) / 'bueno'
            malo.write_bytes(EICAR)
            bueno.write_bytes(geojson())
            self.assertIn('Eicar', antivirus.escanear(malo))
            self.assertIsNone(antivirus.escanear(bueno))


class CorreccionesRevisionTest(CargasBase):
    """Errores encontrados en la revisión del código (noviembre de 2026)."""

    def shp(self):
        FormatosTest.utm(self, self.tmp('agua.shp'), 'ESRI Shapefile')
        return {e: self.tmp(f'agua.{e}').read_bytes() for e in ('shp', 'shx', 'dbf', 'prj')}

    def test_shapefile_con_componentes_de_qgis_y_arcgis(self):
        p = self.shp()
        archivos = [archivo(f'agua.{e}', b) for e, b in p.items()]
        archivos += [archivo('agua.qpj', p['prj']), archivo('agua.sbn', b'\x00' * 120), archivo('agua.sbx', b'\x00' * 120)]
        r = self.enviar(archivos)
        self.assertEqual(r.status_code, 201, r.content)
        d = self.detalle(r.json()['id'])
        self.assertEqual(d['estado'], EN_REVISION, d['revision'])
        self.assertEqual(sorted(a['nombre'].rsplit('.', 1)[1] for a in d['archivos']), ['dbf', 'prj', 'qpj', 'sbn', 'sbx', 'shp', 'shx'])

    def zip_sin(self, falta):
        p = self.shp()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            for e, b in p.items():
                if e != falta:
                    z.writestr(f'datos/agua.{e}', b)
        return archivo('agua.zip', buf.getvalue()), archivo(f'agua.{falta}', p[falta])

    def test_zip_con_componente_anadido_aparte(self):
        zip_, dbf = self.zip_sin('dbf')
        d = self.detalle(self.enviar([zip_, dbf]).json()['id'])
        self.assertEqual((d['estado'], d['entidades']), (EN_REVISION, 2), d['revision'])
        p = next(e for e in Entidad.objects.filter(carga_id=d['id']) if e.geom.geom_type == 'Point')
        self.assertAlmostEqual(p.geom.x, -90.55, places=6)      # el .prj vino dentro del ZIP: se convirtió desde UTM

    def test_zip_incompleto_sin_el_componente_aparte(self):
        zip_, _ = self.zip_sin('dbf')
        self.assertRechazo(self.enviar(zip_), 'faltan componentes')

    def test_componentes_sueltos_solo_con_shp_o_zip(self):
        r = self.enviar([archivo('agua.geojson', geojson()), archivo('agua.dbf', b'\x03' + b'\x00' * 40)])
        self.assertEqual(r.status_code, 422)

    def test_si_la_cola_no_responde_la_carga_se_conserva_y_se_reencola(self):
        from unittest import mock
        from django.core.management import call_command
        from .tasks import procesar
        with mock.patch.object(procesar, 'delay', side_effect=ConnectionError('Redis no responde')):
            r = self.enviar(archivo('agua.geojson', geojson()))
        self.assertEqual(r.status_code, 201, r.content)
        id = r.json()['id']
        d = self.detalle(id)
        self.assertEqual(d['estado'], 'recibida')
        self.assertTrue(any(c[1] == 'Revisión automática en espera' for c in d['revision']))
        self.assertTrue((carpeta_de(id) / 'capa.geojson').exists())        # no se borraron los archivos
        salida = io.StringIO()
        call_command('reencolar_cargas', '--minutos', '0', stdout=salida)
        self.assertIn('1 de 1', salida.getvalue())
        self.assertEqual(self.detalle(id)['estado'], EN_REVISION)


class PublicacionTest(CargasBase):
    """Fase E: cambios de estado por la administración, publicación con versiones, `/capas` y eliminación."""

    def setUp(self):
        super().setUp()
        self.admin = cliente_de('admin', rol=ADMIN)
        self.anonimo = ClienteApi()

    def subir(self, acceso='Interna', **campos):
        r = self.enviar(archivo('agua.geojson', geojson()), estudio={**ESTUDIO, 'sAccess': acceso}, **campos)
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()['id']

    def estado(self, id, estado, nota='', cliente=None):
        return (cliente or self.admin).post(f'/api/cargas/{id}/estado', {'estado': estado, 'nota': nota})

    def publicar(self, id):
        for paso in ('aprobada', 'publicada'):
            r = self.estado(id, paso)
            self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def test_solo_la_administracion_cambia_estados(self):
        id = self.subir()
        r = self.estado(id, 'aprobada', cliente=self.ana)
        self.assertEqual((r.status_code, r.json()['detalle']), (403, 'Esta acción es solo para la administración.'))
        self.assertEqual(self.anonimo.http.post(f'/api/cargas/{id}/estado').status_code, 403)    # sin cabecera ni sesión
        self.assertEqual(self.detalle(id)['transiciones'], [])
        self.assertEqual(self.detalle(id, self.admin)['transiciones'], ['aprobada', 'requiere_correccion', 'archivada'])
        d = self.estado(id, 'aprobada').json()
        self.assertEqual((d['estado'], d['estadoTexto'], d['revisor']), ('aprobada', 'Aprobada', 'admin'))
        self.assertEqual(d['transiciones'], ['publicada', 'requiere_correccion', 'archivada'])
        self.assertEqual(d['historial'][-1]['accion'], 'carga_aprobada')
        self.assertTrue(RegistroBitacora.objects.filter(evento='carga_aprobada', detalle__carga=id, detalle__de='en_revision').exists())

    def test_transiciones_no_permitidas_y_nota_obligatoria(self):
        id = self.subir()
        r = self.estado(id, 'publicada')
        self.assertEqual(r.status_code, 409)
        self.assertIn('«En revisión» a «Publicada»', r.json()['detalle'])
        r = self.estado(id, 'requiere_correccion', nota='   ')
        self.assertEqual((r.status_code, r.json()['campos']), (422, ['nota']))
        self.assertEqual(self.estado(id, 'inventado').status_code, 422)
        self.assertEqual(self.admin.post(f'/api/cargas/{id}/estado', ['aprobada']).status_code, 422)
        self.assertEqual(self.estado('C-000000000000', 'aprobada').status_code, 404)
        d = self.estado(id, 'requiere_correccion', nota='Falta la fuente').json()
        self.assertEqual((d['estado'], d['nota'], d['historial'][-1]['detalle']['nota']), ('requiere_correccion', 'Falta la fuente', 'Falta la fuente'))
        sin_revisar = self.enviar(archivo('agua.geojson', geojson()), procesar=False).json()['id']
        self.assertEqual(self.estado(sin_revisar, 'aprobada').status_code, 409)      # «recibida» solo la mueve el worker

    def test_carga_sin_entidades_no_se_aprueba(self):
        r = self.enviar(archivo('agua.geojson', b'{"type": "FeatureCollection", "features": []}'))
        id = r.json()['id']
        self.assertEqual(self.estado(id, 'en_revision').status_code, 200)
        r = self.estado(id, 'aprobada')
        self.assertEqual(r.status_code, 409)
        self.assertIn('no tiene entidades', r.json()['detalle'])

    def test_publicar_archiva_la_version_anterior(self):
        v1 = self.subir()
        d1 = self.publicar(v1)
        self.assertEqual((d1['estado'], d1['transiciones']), ('publicada', ['archivada']))
        self.assertIsNotNone(d1['publicada'])
        v2 = self.subir()
        d2 = self.detalle(v2, self.admin)
        self.assertEqual((d2['version'], d2['publicadaVigente']['id'], d2['reemplazaId']), (2, v1, v1))
        self.publicar(v2)
        anterior = self.detalle(v1, self.admin)
        self.assertEqual(anterior['estado'], 'archivada')
        self.assertIn('versión 2', anterior['nota'])
        self.assertEqual(anterior['historial'][-1]['accion'], 'capa_reemplazada')
        self.assertEqual(Carga.objects.filter(layer_key='cuerpos-de-agua', estado='publicada').count(), 1)
        self.assertTrue(RegistroBitacora.objects.filter(evento='capa_reemplazada', detalle__carga=v1, detalle__por=v2).exists())
        # Una capa nueva con el mismo nombre no archiva nada
        otra = self.subir(modo='nueva')
        self.publicar(otra)
        self.assertEqual(self.detalle(v2, self.admin)['estado'], 'publicada')

    def test_una_sola_version_publicada_por_capa(self):
        from django.db import IntegrityError, transaction
        v1, v2 = self.subir(), self.subir()
        self.publicar(v1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Carga.objects.filter(pk=v2).update(estado='publicada')

    def test_capas_publicadas_y_acceso(self):
        interna, publica = self.subir('Interna'), self.subir('Pública', capa='Pozos')
        self.subir('Pública', capa='Sin publicar')
        self.publicar(interna)
        self.publicar(publica)
        self.assertEqual([c['nombre'] for c in self.anonimo.get('/api/capas').json()['capas']], ['Pozos'])
        capas = self.ana.get('/api/capas').json()['capas']
        self.assertEqual([c['nombre'] for c in capas], ['Cuerpos de agua', 'Pozos'])
        c = capas[1]
        self.assertEqual((c['id'], c['entidades'], c['layerKey'], c['version'], c['formato'], c['simbologia']), (publica, 2, 'pozos', 1, 'geojson', None))
        self.assertEqual(c['bbox'], [19.8, 19.9, -90.6, -90.5])
        self.assertEqual(c['estudio']['sAccess'], 'Pública')
        self.assertEqual([(v['id'], v['estado']) for v in c['versiones']], [(publica, 'publicada')])
        # Geometría completa: la interna no existe para quien no tiene sesión
        self.assertEqual(self.anonimo.get(f'/api/capas/{interna}.geojson').status_code, 404)
        r = self.anonimo.get(f'/api/capas/{publica}.geojson')
        self.assertEqual((r.status_code, r['Content-Type']), (200, 'application/geo+json'))
        fc = json.loads(b''.join(r.streaming_content))
        self.assertEqual([f['properties']['nombre'] for f in fc['features']], ['Laguna', 'Pozo'])
        self.assertEqual(fc['features'][0]['geometry']['coordinates'][0][0], [-90.6, 19.8])
        self.assertEqual(self.ana.get(f'/api/capas/{interna}.geojson').status_code, 200)
        self.assertEqual(self.ana.get('/api/capas/C-000000000000.geojson').status_code, 404)

    def test_retirar_una_capa_publicada(self):
        id = self.subir('Pública')
        self.publicar(id)
        self.assertEqual(self.estado(id, 'archivada').status_code, 422)          # sin motivo
        d = self.estado(id, 'archivada', nota='Datos desactualizados').json()
        self.assertEqual((d['estado'], d['historial'][-1]['accion'], d['transiciones']), ('archivada', 'capa_retirada', ['en_revision']))
        self.assertEqual(self.anonimo.get('/api/capas').json()['capas'], [])
        self.assertEqual(self.anonimo.get(f'/api/capas/{id}.geojson').status_code, 404)
        self.assertEqual(self.estado(id, 'en_revision').json()['estado'], 'en_revision')    # se puede reabrir

    def test_eliminar_solo_cargas_archivadas(self):
        id = self.subir()
        self.assertEqual(self.admin.delete(f'/api/cargas/{id}').status_code, 409)
        self.estado(id, 'archivada', nota='Duplicada')
        self.assertEqual(self.ana.delete(f'/api/cargas/{id}').status_code, 403)
        carpeta = carpeta_de(id)
        self.assertTrue(carpeta.exists())
        with self.captureOnCommitCallbacks(execute=True):
            r = self.admin.delete(f'/api/cargas/{id}')
        self.assertEqual((r.status_code, r.json()), (200, {'eliminada': id}))
        self.assertFalse(Carga.objects.filter(pk=id).exists())
        self.assertEqual(Entidad.objects.filter(carga_id=id).count(), 0)
        self.assertFalse(carpeta.exists())
        self.assertTrue(RegistroBitacora.objects.filter(evento='carga_eliminada', detalle__carga=id, detalle__archivos=1).exists())
        self.assertEqual(self.admin.delete(f'/api/cargas/{id}').status_code, 404)

    def test_simbologia_de_una_capa_publicada(self):
        id = self.subir()
        estilo = {'mode': 'single', 'color': '#1f6f8b'}
        self.assertEqual(self.admin.put(f'/api/capas/{id}/estilo', {'simbologia': estilo}).status_code, 404)   # aún no publicada
        self.publicar(id)
        self.assertEqual(self.ana.put(f'/api/capas/{id}/estilo', {'simbologia': estilo}).status_code, 403)
        self.assertEqual(self.admin.put(f'/api/capas/{id}/estilo', {'simbologia': 'rojo'}).status_code, 422)
        self.assertEqual(self.admin.put(f'/api/capas/{id}/estilo', {'simbologia': {'x': 'a' * 70000}}).status_code, 422)
        r = self.admin.put(f'/api/capas/{id}/estilo', {'simbologia': estilo})
        self.assertEqual((r.status_code, r.json()['simbologia']), (200, estilo))
        self.assertEqual(self.ana.get('/api/capas').json()['capas'][0]['simbologia'], estilo)
        self.admin.put(f'/api/capas/{id}/estilo', {'simbologia': None})
        self.assertIsNone(self.ana.get('/api/capas').json()['capas'][0]['simbologia'])
        self.assertTrue(RegistroBitacora.objects.filter(evento='estilo_capa', detalle__carga=id, detalle__original=True).exists())
