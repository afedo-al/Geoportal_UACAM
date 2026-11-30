"""`/api/cargas`: recepción en cuarentena, lista, detalle y vista previa.

Quién ve qué: la administración ve todas las cargas; quien investiga, solo las suyas. Los cambios de estado
(aprobar, publicar, archivar) y `/capas` llegan en la fase E.
"""
import json
import logging
import re

from django.contrib.gis.db.models import GeometryField
from django.contrib.gis.db.models.functions import AsGeoJSON
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Func, Max, Value
from django.http import HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from nucleo.bitacora import registrar
from nucleo.drf import es_admin
from nucleo.http import ErrorApi

from . import almacen
from .models import ESTADOS, PUBLICADA, ArchivoCarga, Carga, Entidad, EventoCarga
from .serializers import NuevaCarga, detalle, respuesta_alta, resumen
from .tasks import procesar

registro = logging.getLogger('geoportal.cargas')
_ID = re.compile(r'^C-[0-9a-f]{12}$')
AVISO_COLA = ['warn', 'Revisión automática en espera',
              'El servicio de tareas no respondió. La carga está guardada y se revisará cuando vuelva a estar disponible.']


def encolar(carga_id):
    """Pide la revisión automática. Si la cola (Redis) no responde, la carga ya está guardada: se deja en «recibida»
    con un aviso, sin borrar sus archivos, y `manage.py reencolar_cargas` la vuelve a pedir."""
    try:
        procesar.delay(carga_id)
        return True
    except Exception:                               # Redis caído o mal configurado
        registro.exception('No se pudo encolar la revisión de la carga %s', carga_id)
        carga = Carga.objects.filter(pk=carga_id).first()
        if carga is not None and AVISO_COLA not in carga.revision:
            Carga.objects.filter(pk=carga_id).update(revision=[*carga.revision, AVISO_COLA])
        return False
VISTA_PREVIA_MAX = 20_000
REVISION_RECEPCION = [
    ['ok', 'Recibida en cuarentena', 'Los archivos se guardaron fuera del sitio público con su huella SHA-256.'],
    ['info', 'Revisión automática', 'Antivirus, verificación del contenido y lectura con GDAL en curso.'],
]


def _visibles(request):
    qs = Carga.objects.select_related('creado_por', 'reemplaza')
    return qs if es_admin(request) else qs.filter(creado_por=request.user)


def _buscar(request, id):
    if not _ID.match(id):
        raise ErrorApi(404, 'No se encontró la carga.')
    carga = _visibles(request).filter(pk=id).first()
    if carga is None:
        raise ErrorApi(404, 'No se encontró la carga.')
    return carga


def _nueva_version(clave, modo):
    """Clave y versión de la carga. `nueva` busca una clave libre (clave-2, clave-3…); `actualizar` suma una versión."""
    if modo == 'nueva' and Carga.objects.filter(layer_key=clave).exists():
        base = clave[:84]
        n = 2
        while Carga.objects.filter(layer_key=f'{base}-{n}').exists():
            n += 1
        clave = f'{base}-{n}'
    ultima = Carga.objects.filter(layer_key=clave).aggregate(v=Max('version'))['v'] or 0
    return clave, ultima + 1


class Cargas(APIView):
    def get(self, request):
        estado = request.query_params.get('estado', '')
        validos = {e for e, _ in ESTADOS}
        if estado and estado not in validos:
            raise ErrorApi(422, 'Estado no válido.', campos=['estado'])
        qs = _visibles(request)
        totales = {e: 0 for e in validos}
        totales.update({f['estado']: f['n'] for f in qs.order_by().values('estado').annotate(n=Count('id'))})
        lista = qs.filter(estado=estado) if estado else qs
        return Response({'cargas': [resumen(c) for c in lista[:500]], 'totales': totales})

    def post(self, request):
        entrada = NuevaCarga(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        archivos = request.FILES.getlist('archivos')
        formato, _ = almacen.clasificar([f.name for f in archivos])
        if formato in ('csv', 'xlsx') and not datos.get('mapeo'):
            raise ErrorApi(422, 'Indica qué columnas son X e Y (mapeo).', campos=['mapeo'])

        carga = Carga(titulo=datos['capa'], modo=datos['modo'], formato=formato, estudio=datos['estudio'],
                      crs_declarado=datos.get('crs', ''), mapeo=datos.get('mapeo'), creado_por=request.user)
        guardados = almacen.guardar(carga.id, archivos)
        guardada = False
        try:
            huella = datos.get('sha256')
            if huella and huella not in {g[3] for g in guardados}:
                raise ErrorApi(422, 'La huella SHA-256 no coincide con ningún archivo recibido. Vuelve a enviarla.', campos=['sha256'])
            for intento in range(3):
                try:
                    with transaction.atomic():
                        carga.revision = [r[:] for r in REVISION_RECEPCION]
                        carga.layer_key, carga.version = _nueva_version(datos['clave'], datos['modo'])
                        carga.reemplaza = Carga.objects.filter(layer_key=carga.layer_key, estado=PUBLICADA).order_by('-version').first()
                        if carga.reemplaza:
                            carga.revision.insert(0, ['info', 'Actualización de capa publicada',
                                                      f'Al publicarse esta versión, la anterior («{carga.reemplaza.titulo}») se archivará.'])
                        carga.save(force_insert=True)
                        ArchivoCarga.objects.bulk_create([ArchivoCarga(carga=carga, nombre=n, ruta=r, tam=t, sha256=h) for n, r, t, h in guardados])
                        EventoCarga.objects.create(carga=carga, accion='carga_recibida', usuario=request.user.get_username(),
                                                   detalle={'archivos': len(guardados)})
                        registrar(request, 'carga_recibida', carga=carga.id, capa=carga.layer_key, version=carga.version)
                        transaction.on_commit(lambda: encolar(carga.id))
                    guardada = True
                    break
                except IntegrityError:          # dos envíos de la misma capa a la vez: se recalcula la versión
                    if intento == 2:
                        raise
        except BaseException:
            if not guardada:                        # si la carga ya quedó en la base, sus archivos se conservan
                almacen.borrar(carga.id)
            raise
        carga.refresh_from_db()
        return Response(respuesta_alta(carga), status=201)


class DetalleCarga(APIView):
    def get(self, request, id):
        return Response(detalle(_buscar(request, id)))


class VistaPrevia(APIView):
    """GeoJSON simplificado para dibujar en la pantalla Revisión (no es la geometría completa)."""

    def get(self, request, id):
        carga = _buscar(request, id)
        if not carga.entidades:
            raise ErrorApi(404, 'Esta carga no tiene vista previa.')
        tolerancia = 0.0
        if carga.bbox is not None:
            oeste, sur, este, norte = carga.bbox.extent
            tolerancia = max(este - oeste, norte - sur) / 4000
        geom = F('geom')
        if tolerancia > 0:
            geom = Func(geom, Value(tolerancia), function='ST_SimplifyPreserveTopology', output_field=GeometryField(srid=4326))
        filas = (Entidad.objects.filter(carga=carga).order_by('orden')
                 .annotate(gj=AsGeoJSON(geom, precision=6)).values_list('gj', 'propiedades')[:VISTA_PREVIA_MAX])
        partes = [json.dumps({'type': 'Feature', 'properties': p})[:-1] + ', "geometry": ' + (gj or 'null') + '}' for gj, p in filas]
        cuerpo = '{"type": "FeatureCollection", "truncada": %s, "features": [%s]}' % (
            'true' if carga.entidades > VISTA_PREVIA_MAX else 'false', ', '.join(partes))
        return HttpResponse(cuerpo, content_type='application/geo+json')
