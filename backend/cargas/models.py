"""Cargas de capas: lo que se sube desde la pantalla Carga y pasa por revisión antes de publicarse.

Una carga es una versión de una capa (`layer_key`). Sus archivos originales se guardan en cuarentena, fuera de la
raíz web; sus entidades, ya convertidas a WGS 84, en PostGIS (de ahí saldrán las teselas de Martin al publicarse).
"""
import secrets

from django.conf import settings
from django.contrib.gis.db import models

RECIBIDA = 'recibida'
EN_REVISION = 'en_revision'
REQUIERE_CORRECCION = 'requiere_correccion'
APROBADA = 'aprobada'
PUBLICADA = 'publicada'
ARCHIVADA = 'archivada'

ESTADOS = [
    (RECIBIDA, 'Recibida'),                         # en cuarentena, la revisa el worker (antivirus y GDAL)
    (EN_REVISION, 'En revisión'),                   # pasó la revisión automática; espera a la administración
    (REQUIERE_CORRECCION, 'Requiere corrección'),
    (APROBADA, 'Aprobada'),
    (PUBLICADA, 'Publicada'),
    (ARCHIVADA, 'Archivada'),
]
TEXTO_ESTADO = dict(ESTADOS)

# Cambios de estado que hace la administración (pantalla Revisión). «recibida» solo la mueve el worker.
TRANSICIONES = {
    EN_REVISION: [APROBADA, REQUIERE_CORRECCION, ARCHIVADA],
    APROBADA: [PUBLICADA, REQUIERE_CORRECCION, ARCHIVADA],
    REQUIERE_CORRECCION: [EN_REVISION, ARCHIVADA],
    PUBLICADA: [ARCHIVADA],
    ARCHIVADA: [EN_REVISION],
}
CON_NOTA = {REQUIERE_CORRECCION, ARCHIVADA}            # devolver o archivar exige el motivo


def nuevo_id():
    return f'C-{secrets.token_hex(6)}'


class Carga(models.Model):
    id = models.CharField(primary_key=True, max_length=40, default=nuevo_id, editable=False)
    layer_key = models.CharField(max_length=90, db_index=True)
    version = models.PositiveIntegerField(default=1)
    titulo = models.CharField(max_length=200)
    modo = models.CharField(max_length=12, default='actualizar')
    formato = models.CharField(max_length=20, blank=True)
    estado = models.CharField(max_length=24, choices=ESTADOS, default=RECIBIDA, db_index=True)
    estudio = models.JSONField(default=dict)
    crs_declarado = models.CharField(max_length=40, blank=True)       # lo que indicó la persona (p. ej. EPSG:32615)
    mapeo = models.JSONField(null=True, blank=True)                   # columnas X/Y de un CSV o Excel
    crs_origen = models.CharField(max_length=200, blank=True)         # lo que GDAL leyó del archivo
    entidades = models.PositiveIntegerField(default=0)
    geometrias = models.JSONField(default=list)                       # tipos encontrados, p. ej. ["Polygon"]
    atributos = models.JSONField(default=list)                        # nombres de campo
    bbox = models.PolygonField(srid=4326, null=True, blank=True)
    revision = models.JSONField(default=list)                         # [[nivel, título, detalle], ...]
    nota = models.CharField(max_length=2000, blank=True)
    revisor = models.CharField(max_length=150, blank=True)                 # último cambio de estado por la administración
    publicada = models.DateTimeField(null=True, blank=True)               # cuándo se publicó esta versión
    simbologia = models.JSONField(null=True, blank=True)                  # estilo guardado desde el panel de simbología
    reemplaza = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    creada = models.DateTimeField(auto_now_add=True, db_index=True)
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-creada', '-id']
        constraints = [
            models.UniqueConstraint(fields=['layer_key', 'version'], name='carga_version_unica'),
            # Una sola versión publicada por capa: dos publicaciones a la vez no pueden dejar dos en el mapa
            models.UniqueConstraint(fields=['layer_key'], condition=models.Q(estado='publicada'), name='carga_una_publicada'),
        ]

    @property
    def estado_texto(self):
        return TEXTO_ESTADO.get(self.estado, self.estado)

    def __str__(self):
        return f'{self.id} · {self.titulo} v{self.version}'


class ArchivoCarga(models.Model):
    """Un archivo original, tal como llegó. `ruta` es relativa a la cuarentena; el nombre en disco no lo elige el cliente."""

    carga = models.ForeignKey(Carga, on_delete=models.CASCADE, related_name='archivos')
    nombre = models.CharField(max_length=180)
    ruta = models.CharField(max_length=200)
    tam = models.BigIntegerField()
    sha256 = models.CharField(max_length=64)
    antivirus = models.CharField(max_length=120, blank=True)          # «limpio», firma encontrada o «sin escanear»

    class Meta:
        ordering = ['id']


class Entidad(models.Model):
    """Una entidad de la capa ya convertida a WGS 84. El índice espacial sirve para la vista previa y para Martin."""

    carga = models.ForeignKey(Carga, on_delete=models.CASCADE, related_name='+')
    orden = models.PositiveIntegerField()
    geom = models.GeometryField(srid=4326, spatial_index=True)
    propiedades = models.JSONField(default=dict)

    class Meta:
        ordering = ['carga', 'orden']
        indexes = [models.Index(fields=['carga', 'orden'])]


class EventoCarga(models.Model):
    """Historial de una carga (lo que muestra la pantalla Revisión). La bitácora general registra lo mismo."""

    carga = models.ForeignKey(Carga, on_delete=models.CASCADE, related_name='historial')
    accion = models.CharField(max_length=40)
    fecha = models.DateTimeField(auto_now_add=True)
    usuario = models.CharField(max_length=150, blank=True)
    detalle = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['fecha', 'id']
