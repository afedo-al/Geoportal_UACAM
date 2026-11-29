"""Ficha del estudio y clave de la capa. Mismas reglas que web/src/lib/study-fields.js y layer-key.js."""
import re
import unicodedata

from nucleo.http import ErrorApi

THEMES = ['Hidrología', 'Suelos', 'Riesgos', 'Vegetación', 'Topografía', 'Clima', 'División territorial', 'Fauna', 'Levantamiento de campo']
LICENSES = ['CC BY 4.0', 'CC BY-NC 4.0', 'CC BY-NC 2.5 MX', 'Uso restringido (solo CEDESU)']
ACCESS = ['Pública', 'Interna']
STUDY_FIELDS = ['sTitle', 'sTheme', 'sDate', 'sResp', 'sSource', 'sLic', 'sAccess', 'sDesc', 'sLineage', 'sKeywords']
STUDY_REQ = ['sTitle', 'sTheme', 'sDate', 'sResp', 'sLic', 'sAccess']
LISTAS = {'sTheme': THEMES, 'sLic': LICENSES, 'sAccess': ACCESS}
MAXIMOS = {'sTitle': 200, 'sDesc': 4000, 'sLineage': 4000}
MAXIMO = 500

_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
_EXT = re.compile(r'\.(geojson|json|shp|zip|kml|kmz|gpx|csv|xlsx?|gpkg|tiff?)$')


def layer_key(nombre):
    texto = unicodedata.normalize('NFD', str(nombre or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c)).lower()
    texto = _EXT.sub('', texto)
    texto = re.sub(r'[^a-z0-9]+', '-', texto).strip('-')[:80]
    return texto or 'capa'


def validar_estudio(datos):
    """Ficha limpia. 422 con la lista de `campos` que faltan o no son válidos; el servidor no inventa valores."""
    if not isinstance(datos, dict):
        raise ErrorApi(422, 'La ficha del estudio debe ser un objeto JSON.', campos=['estudio'])
    limpio, malos = {}, []
    for campo in STUDY_FIELDS:
        valor = datos.get(campo, '')
        if valor is None:
            valor = ''
        if not isinstance(valor, str):
            malos.append(campo)
            continue
        valor = _CONTROL.sub(' ', valor).strip()
        if len(valor) > MAXIMOS.get(campo, MAXIMO):
            malos.append(campo)
            continue
        if campo in LISTAS and valor and valor not in LISTAS[campo]:
            malos.append(campo)
            continue
        if campo in STUDY_REQ and not valor:
            malos.append(campo)
            continue
        limpio[campo] = valor
    if malos:
        raise ErrorApi(422, 'Faltan datos de la ficha del estudio o no son válidos.', campos=malos)
    return limpio
