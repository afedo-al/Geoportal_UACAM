"""`/api/cargas`: recepción en cuarentena, lista, detalle, vista previa, cambios de estado y eliminación.
`/api/capas`: las capas publicadas, su geometría y su simbología.

Quién ve qué: la administración ve todas las cargas; quien investiga, solo las suyas. Solo la administración
cambia estados, elimina y guarda la simbología. En `/capas`, sin sesión solo se ven las de acceso «Pública».
"""
import json
import logging
import re

from django.contrib.gis.db.models import GeometryField
from django.contrib.gis.db.models.functions import AsGeoJSON
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Func, Max, Value
from django.http import HttpResponse, StreamingHttpResponse
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from nucleo.bitacora import registrar
from nucleo.drf import SesionOpcional, es_admin
from nucleo.http import ErrorApi

from . import almacen
from .models import (APROBADA, ARCHIVADA, CON_NOTA, EN_REVISION, ESTADOS, PUBLICADA, REQUIERE_CORRECCION, TEXTO_ESTADO,
                     TRANSICIONES, ArchivoCarga, Carga, Entidad, EventoCarga)
from .serializers import NuevaCarga, capa, detalle, respuesta_alta, resumen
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
        admin = es_admin(request)
        return Response({'cargas': [resumen(c, admin) for c in lista[:500]], 'totales': totales})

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
        return Response(detalle(_buscar(request, id), es_admin(request)))

    def delete(self, request, id):
        """Eliminación definitiva de una carga archivada: entidades, archivos e historial. La bitácora la conserva."""
        _solo_admin(request)
        with transaction.atomic():
            carga = _bloquear(id)
            if carga.estado != ARCHIVADA:
                raise ErrorApi(409, 'Solo se pueden eliminar cargas archivadas. Archívala primero.')
            registrar(request, 'carga_eliminada', carga=carga.id, capa=carga.layer_key, version=carga.version,
                      titulo=carga.titulo, archivos=carga.archivos.count(), entidades=carga.entidades)
            Entidad.objects.filter(carga=carga).delete()
            carga.delete()
            transaction.on_commit(lambda: almacen.borrar(id))
        return Response({'eliminada': id})


# ---------------- cambios de estado (pantalla Revisión) ----------------
_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
ACCION = {APROBADA: 'carga_aprobada', PUBLICADA: 'capa_publicada', REQUIERE_CORRECCION: 'carga_devuelta',
          ARCHIVADA: 'carga_archivada', EN_REVISION: 'carga_reabierta'}


def _solo_admin(request):
    if not es_admin(request):
        raise ErrorApi(403, 'Esta acción es solo para la administración.')


def _bloquear(id):
    """La carga, bloqueada hasta el final de la transacción: dos cambios a la vez no se pisan."""
    carga = Carga.objects.select_for_update().filter(pk=id).first() if _ID.match(id) else None
    if carga is None:
        raise ErrorApi(404, 'No se encontró la carga.')
    return carga


def _evento(request, carga, accion, **detalle):
    EventoCarga.objects.create(carga=carga, accion=accion, usuario=request.user.get_username(), detalle=detalle)
    registrar(request, accion, carga=carga.id, capa=carga.layer_key, version=carga.version, **detalle)


class EstadoCarga(APIView):
    """`POST /cargas/<id>/estado` `{ estado, nota }`. Publicar archiva, en la misma transacción, la versión
    publicada anterior de la misma capa; la restricción `carga_una_publicada` impide que queden dos."""

    def post(self, request, id):
        _solo_admin(request)
        datos = request.data if isinstance(request.data, dict) else {}
        estado = datos.get('estado')
        nota = datos.get('nota') or ''
        if estado not in TEXTO_ESTADO:
            raise ErrorApi(422, 'Estado no válido.', campos=['estado'])
        if not isinstance(nota, str) or len(nota) > 2000:
            raise ErrorApi(422, 'La nota debe ser un texto de hasta 2000 caracteres.', campos=['nota'])
        nota = _CONTROL.sub(' ', nota).strip()
        if estado in CON_NOTA and not nota:
            raise ErrorApi(422, 'Escribe el motivo: lo verá quien envió la capa.', campos=['nota'])
        usuario = request.user.get_username()
        try:
            with transaction.atomic():
                carga = _bloquear(id)
                anterior = carga.estado
                if estado not in TRANSICIONES.get(anterior, []):
                    raise ErrorApi(409, f'No se puede pasar de «{carga.estado_texto}» a «{TEXTO_ESTADO[estado]}».')
                if estado in (APROBADA, PUBLICADA) and not carga.entidades:
                    raise ErrorApi(409, 'Esta carga no tiene entidades: no se puede aprobar ni publicar.')
                ahora = timezone.now()
                if estado == PUBLICADA:
                    previas = Carga.objects.select_for_update().filter(layer_key=carga.layer_key, estado=PUBLICADA).exclude(pk=carga.pk)
                    for previa in previas:
                        previa.estado, previa.revisor = ARCHIVADA, usuario
                        previa.nota = f'Archivada al publicarse la versión {carga.version} («{carga.titulo}»).'
                        previa.save(update_fields=['estado', 'revisor', 'nota', 'actualizada'])
                        _evento(request, previa, 'capa_reemplazada', nota=previa.nota, por=carga.id)
                    carga.publicada = ahora
                carga.estado, carga.nota, carga.revisor = estado, nota, usuario
                carga.save(update_fields=['estado', 'nota', 'revisor', 'publicada', 'actualizada'])
                accion = 'capa_retirada' if anterior == PUBLICADA else ACCION[estado]
                _evento(request, carga, accion, nota=nota, de=anterior, a=estado)
        except IntegrityError:
            raise ErrorApi(409, 'Otra versión de esta capa se acaba de publicar. Actualiza la lista y vuelve a intentarlo.')
        carga.refresh_from_db()
        return Response(detalle(carga, admin=True))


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


# ---------------- capas publicadas ----------------
def _publicadas(request):
    """Capas publicadas que puede ver quien pide: con sesión, todas; sin sesión, solo las de acceso «Pública»."""
    qs = Carga.objects.filter(estado=PUBLICADA)
    return qs if getattr(request, 'rol', None) else qs.filter(estudio__sAccess='Pública')


def _capa(request, id):
    carga = _publicadas(request).filter(pk=id).first() if _ID.match(id) else None
    if carga is None:                                # una capa interna sin sesión responde igual que una inexistente
        raise ErrorApi(404, 'No se encontró la capa.')
    return carga


class Capas(APIView):
    permission_classes = [SesionOpcional]

    def get(self, request):
        publicadas = list(_publicadas(request).order_by('titulo', 'id')[:500])
        versiones = Carga.objects.filter(layer_key__in={c.layer_key for c in publicadas}, estado__in=[PUBLICADA, ARCHIVADA])
        if not getattr(request, 'rol', None):
            versiones = versiones.filter(estudio__sAccess='Pública')
        por_capa = {}
        for v in versiones.order_by('-version').only('id', 'layer_key', 'version', 'estado', 'publicada', 'actualizada'):
            por_capa.setdefault(v.layer_key, []).append(v)
        return Response({'capas': [capa(c, por_capa.get(c.layer_key, [])) for c in publicadas]})


class GeometriaCapa(APIView):
    """`GET /capas/<id>.geojson`: geometría completa. Se envía por partes para no armar capas grandes en memoria."""
    permission_classes = [SesionOpcional]

    def get(self, request, id):
        carga = _capa(request, id)
        filas = (Entidad.objects.filter(carga=carga).order_by('orden')
                 .annotate(gj=AsGeoJSON('geom', precision=6)).values_list('gj', 'propiedades').iterator(chunk_size=2000))

        def partes():
            yield '{"type": "FeatureCollection", "features": ['
            for i, (gj, p) in enumerate(filas):
                yield (', ' if i else '') + json.dumps({'type': 'Feature', 'properties': p})[:-1] + ', "geometry": ' + (gj or 'null') + '}'
            yield ']}'
        return StreamingHttpResponse(partes(), content_type='application/geo+json')


SIMBOLOGIA_MAX = 64 * 1024


class EstiloCapa(APIView):
    """`PUT /capas/<id>/estilo` `{ simbologia }`: la simbología con que se dibuja para todos (`null` = la original)."""

    def put(self, request, id):
        _solo_admin(request)
        simbologia = request.data.get('simbologia') if isinstance(request.data, dict) else None
        if simbologia is not None and (not isinstance(simbologia, dict) or len(json.dumps(simbologia)) > SIMBOLOGIA_MAX):
            raise ErrorApi(422, 'La simbología debe ser un objeto de hasta 64 KB.', campos=['simbologia'])
        with transaction.atomic():
            carga = Carga.objects.select_for_update().filter(pk=id, estado=PUBLICADA).first() if _ID.match(id) else None
            if carga is None:
                raise ErrorApi(404, 'No se encontró la capa.')
            carga.simbologia = simbologia
            carga.save(update_fields=['simbologia', 'actualizada'])
            registrar(request, 'estilo_capa', carga=carga.id, capa=carga.layer_key, original=simbologia is None)
        return Response({'id': carga.id, 'simbologia': carga.simbologia})
