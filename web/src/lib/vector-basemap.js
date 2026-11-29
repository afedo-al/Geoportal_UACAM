/* Capas de mapa base compartidas por el visor, la bienvenida y los mapas pequeños (captura GPS y vista previa).
   Los fondos de MapTiler son estilos vectoriales: se pide el style.json, se cambian sus fuentes por la del sitio y se
   aplica con ol-mapbox-style. La biblioteca y la capa de teselas vectoriales se cargan solo aquí, para que quien no
   usa esos fondos no las descargue. */
import TileLayer from 'ol/layer/Tile.js';
import XYZ from 'ol/source/XYZ.js';
import { adaptarFuentes } from './basemap-style.js';

export async function crearCapaVectorial(def, { zIndex = 0, visible = true } = {}) {
  const response = await fetch(def.style, { credentials: 'omit', referrerPolicy: 'strict-origin-when-cross-origin' });
  if (!response.ok) throw new Error(`MapTiler respondió ${response.status}`);
  const style = adaptarFuentes(await response.json());
  const [{ default: VectorTileLayer }, { applyStyle, applyBackground }] = await Promise.all([
    import('ol/layer/VectorTile.js'), import('ol-mapbox-style')
  ]);
  const layer = new VectorTileLayer({ declutter: true, zIndex, visible });
  await applyStyle(layer, style, { styleUrl: def.style });
  await applyBackground(layer, style);
  const source = layer.getSource();
  if (source && def.attributions) source.setAttributions(def.attributions);
  return layer;
}

/* Capa de un fondo cualquiera: vectorial (def.style) o de teselas raster (def.url / def.urls) */
export async function crearCapaBase(def, opciones = {}) {
  if (def.style) return crearCapaVectorial(def, opciones);
  return new TileLayer({
    zIndex: opciones.zIndex ?? 0, visible: opciones.visible ?? true,
    source: new XYZ({ url: def.url, urls: def.urls, maxZoom: def.maxZoom, attributions: def.attributions, crossOrigin: 'anonymous' })
  });
}
