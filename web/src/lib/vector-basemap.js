/* Capa vectorial del fondo «Sin límites» (estilo de MapTiler), compartida por el visor y la bienvenida.
   Se pide el style.json, se cambian sus fuentes por la del sitio y se aplica con ol-mapbox-style. La biblioteca y la
   capa de teselas vectoriales se cargan solo aquí, para que quien no usa el estilo no las descargue. */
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
