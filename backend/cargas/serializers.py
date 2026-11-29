"""Entrada y salida de `/api/cargas` con la forma que espera la interfaz (docs/api-contrato.md)."""
import json

from rest_framework import serializers

from nucleo.http import ErrorApi

from .estudio import layer_key, validar_estudio
from .models import TEXTO_ESTADO

SHA256 = r'^[0-9a-f]{64}$'


class JSONTexto(serializers.Field):
    """Un campo de formulario multipart que trae JSON como texto."""

    def to_internal_value(self, data):
        if isinstance(data, (dict, list)):
            return data
        try:
            return json.loads(data)
        except (TypeError, ValueError):
            raise serializers.ValidationError('No es un JSON válido.')


class NuevaCarga(serializers.Serializer):
    capa = serializers.CharField(max_length=200, trim_whitespace=True)
    clave = serializers.CharField(max_length=200, required=False, allow_blank=True)
    modo = serializers.ChoiceField(choices=['actualizar', 'nueva'], required=False, default='actualizar')
    sha256 = serializers.RegexField(SHA256, required=False, allow_blank=True)
    estudio = JSONTexto()
    crs = serializers.CharField(max_length=40, required=False, allow_blank=True)
    mapeo = JSONTexto(required=False)

    def validate_estudio(self, valor):
        try:
            return validar_estudio(valor)
        except ErrorApi as e:
            raise serializers.ValidationError(f'{e.detalle} ({", ".join(e.extra.get("campos", []))})')

    def validate_mapeo(self, valor):
        if valor is None:
            return None
        if not isinstance(valor, dict) or not all(isinstance(valor.get(k), int) and not isinstance(valor.get(k), bool) for k in ('x', 'y')):
            raise serializers.ValidationError('El mapeo debe indicar las columnas x e y como números.')
        crs = str(valor.get('crs') or 'wgs84')[:20]
        return {'x': valor['x'], 'y': valor['y'], 'crs': crs}

    def validate(self, datos):
        datos['clave'] = layer_key(datos.get('clave') or datos['capa'])
        return datos


def _bbox(carga):
    """[S, N, O, E], como lo muestra la pantalla Revisión."""
    if carga.bbox is None:
        return None
    oeste, sur, este, norte = carga.bbox.extent
    return [round(sur, 6), round(norte, 6), round(oeste, 6), round(este, 6)]


def resumen(carga):
    return {
        'id': carga.id, 'layerKey': carga.layer_key, 'version': carga.version, 'titulo': carga.titulo, 'capa': carga.titulo,
        'formato': carga.formato, 'estado': carga.estado, 'estadoTexto': carga.estado_texto,
        'acceso': carga.estudio.get('sAccess', 'Interna'),
        'autor': carga.creado_por.get_username() if carga.creado_por_id else '',
        'creada': carga.creada.isoformat(), 'actualizada': carga.actualizada.isoformat(),
        'entidades': carga.entidades, 'tieneGeometria': carga.entidades > 0,
        'crs': carga.crs_origen, 'bbox': _bbox(carga),
        'revisor': '', 'publicada': None,
        'transiciones': [],               # cambios de estado por la administración: fase E
    }


def detalle(carga):
    datos = resumen(carga)
    datos.update({
        'estudio': carga.estudio, 'revision': carga.revision, 'nota': carga.nota,
        'geometrias': carga.geometrias, 'atributos': carga.atributos,
        'reemplazaId': carga.reemplaza_id, 'reemplazaTitulo': carga.reemplaza.titulo if carga.reemplaza_id else None,
        'archivos': [{'nombre': a.nombre, 'tam': a.tam, 'sha256': a.sha256, 'antivirus': a.antivirus} for a in carga.archivos.all()],
        'historial': [{'accion': e.accion, 'fecha': e.fecha.isoformat(), 'usuario': e.usuario, 'detalle': e.detalle}
                      for e in carga.historial.all()],
    })
    return datos


def respuesta_alta(carga):
    return {'id': carga.id, 'estado': carga.estado, 'estadoTexto': TEXTO_ESTADO[carga.estado], 'revision': carga.revision,
            'layerKey': carga.layer_key, 'version': carga.version}
