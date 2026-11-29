"""Revisión automática de una carga en el worker: antivirus, contenido y lectura con GDAL.

Termina en `en_revision` (espera a la administración) o en `requiere_correccion` con el motivo. Se puede repetir sin
duplicar nada: solo actúa sobre cargas `recibida` y reemplaza las entidades que hubiera.
"""
import logging

from celery import shared_task
from celery.exceptions import SoftTimeLimitExceeded
from django.contrib.gis.geos import Polygon
from django.db import transaction

from nucleo.models import RegistroBitacora

from . import antivirus
from .almacen import Rechazo, borrar, carpeta_de, extension, revisar_contenido
from .models import EN_REVISION, RECIBIDA, REQUIERE_CORRECCION, ArchivoCarga, Carga, Entidad, EventoCarga
from .procesar import Lector

registro = logging.getLogger('geoportal.cargas')
LOTE = 2000
REINTENTOS_ANTIVIRUS = 5


def _evento(carga, accion, **detalle):
    EventoCarga.objects.create(carga=carga, accion=accion, usuario='Revisión automática', detalle=detalle)
    RegistroBitacora.objects.create(evento=accion, usuario=carga.creado_por, usuario_texto='revision-automatica',
                                    detalle={'carga': carga.id, **detalle})


def _devolver(carga, titulo, detalle=''):
    with transaction.atomic():
        Entidad.objects.filter(carga=carga).delete()
        carga.revision = [*carga.revision, ['err', titulo, detalle]]
        carga.estado = REQUIERE_CORRECCION
        carga.entidades = 0
        carga.bbox = None
        carga.save()
        _evento(carga, 'carga_rechazada', motivo=titulo)


def _antivirus(carga, carpeta):
    if not antivirus.activo():
        ArchivoCarga.objects.filter(carga=carga).update(antivirus=antivirus.SIN_ESCANEAR)
        return ['warn', 'Antivirus no configurado', 'Este servidor no tiene ClamAV; los archivos no se escanearon.']
    for a in carga.archivos.all():
        firma = antivirus.escanear(carpeta / a.ruta)
        if firma:
            a.antivirus = firma[:120]
            a.save(update_fields=['antivirus'])
            borrar(carga.id)                                      # nada infectado se queda en el disco
            raise Rechazo(f'ClamAV encontró «{firma[:80]}» en «{a.nombre}»', 'Los archivos se eliminaron. Nada se publicó.')
        a.antivirus = antivirus.LIMPIO
        a.save(update_fields=['antivirus'])
    return ['ok', 'Antivirus', f'ClamAV no encontró amenazas en {carga.archivos.count()} archivos.']


@shared_task(bind=True, name='cargas.procesar', max_retries=REINTENTOS_ANTIVIRUS)
def procesar(self, carga_id):
    carga = Carga.objects.filter(pk=carga_id, estado=RECIBIDA).first()
    if carga is None:
        return 'nada que hacer'
    carpeta = carpeta_de(carga.id)
    try:
        revision = [_antivirus(carga, carpeta)]
        for a in carga.archivos.all():
            revisar_contenido(carpeta / a.ruta, extension(a.ruta), a.nombre)
        revision.append(['ok', 'Contenido verificado', 'Cada archivo corresponde a su formato.'])

        with transaction.atomic():
            Entidad.objects.filter(carga=carga).delete()
            pendientes = []

            def guardar(geom, propiedades):
                pendientes.append(Entidad(carga=carga, orden=len(pendientes) + guardar.escritas, geom=geom, propiedades=propiedades))
                if len(pendientes) >= LOTE:
                    Entidad.objects.bulk_create(pendientes)
                    guardar.escritas += len(pendientes)
                    pendientes.clear()
            guardar.escritas = 0

            lector = Lector(carga, carpeta, guardar)
            lector.leer()
            if pendientes:
                Entidad.objects.bulk_create(pendientes)

            carga.entidades = lector.n
            carga.geometrias = sorted(lector.tipos)
            carga.atributos = lector.campos
            carga.crs_origen = lector.crs_origen[:200]
            carga.bbox = Polygon.from_bbox(lector.extent) if lector.extent else None
            if carga.bbox is not None:
                carga.bbox.srid = 4326
            carga.revision = [*carga.revision, *revision, *lector.revision,
                              ['info', 'En espera de revisión', 'Una persona administradora la revisa antes de publicarla.']]
            carga.estado = EN_REVISION
            carga.save()
            _evento(carga, 'carga_en_revision', entidades=lector.n)
    except Rechazo as r:
        _devolver(carga, r.titulo, r.detalle)
    except antivirus.AntivirusNoDisponible as e:
        # Sin worker (tareas en el mismo proceso) no hay a quién reintentar más tarde: se devuelve ya.
        if self.request.called_directly or self.request.is_eager or self.request.retries >= self.max_retries:
            registro.error('Carga %s sin antivirus disponible: %s', carga.id, e)
            _devolver(carga, 'No se pudo pasar por el antivirus', 'El servidor no logró revisarla. Vuelve a enviarla más tarde.')
            return carga.estado
        raise self.retry(exc=e, countdown=30 * (self.request.retries + 1))
    except OSError as e:
        registro.error('Carga %s: no se pudo leer un archivo de la cuarentena: %s', carga.id, e)
        _devolver(carga, 'No se pudo leer un archivo en la cuarentena', 'El sistema del servidor lo bloqueó. Nada se publicó.')
    except SoftTimeLimitExceeded:
        _devolver(carga, 'La revisión tardó demasiado', 'Divide la capa en partes más pequeñas o simplifícala.')
    except Exception:
        registro.exception('Falló la revisión de la carga %s', carga.id)
        _devolver(carga, 'Error del servidor al revisar la capa', 'Avisa a la administración. Nada se publicó.')
    return carga.estado
