/* Capas: registro, visibilidad, selección, ficha de metadatos y capas de la sesión */
import { reactive, markRaw, nextTick } from 'vue';
import GeoJSON from 'ol/format/GeoJSON.js';
import { transformExtent } from 'ol/proj.js';
import { DATASETS, CONTACTO_CEDESU } from '../lib/datasets.js';
import { store, downloadBlob } from '../lib/format.js';
import {
  RAMPS, DEFAULT_RAMP, PALETTES, DEFAULT_PALETTE, METHODS, MAX_CATEGORIES, rampColors, numericValues, isNumericField,
  classBreaks, classOf, classLabels, classCounts, histogram, categories, categoryKey, paletteColor,
  MANUAL, manualBreaks, ruleIndex, ruleCounts, compileRule
} from '../lib/classify.js';
import { mapHooks, createVectorLayer, vectorStyle, addLayer, removeLayer, flyToExtent, bboxToExtent } from './map.js';
import { ui, showToast, startTask, setDock, confirmAction } from './ui.js';
import { session, onSessionStart, onSessionEnd } from './session.js';
import { api, apiHref, hasApi } from '../lib/api.js';
import { loadReviewDemo } from '../lib/local-review.js';
import { BRAND } from '../lib/brand.js';
import { onStudyChange, onStudyDeleted, metaFromStudy, studyEntry } from './studies.js';
import { router } from '../router.js';

export const layers = reactive({
  entries: [],
  selected: null,
  feature: null,       // entidad seleccionada: { layer, index, total, props, geomType }
  tab: 'info',         // pestaña activa del panel de propiedades
  collapsed: store.get('collapsedGroups', []),
  filter: ''
});

const featureIndex = new WeakMap();   // entidad de OpenLayers → posición en el GeoJSON original
const featuresOf = new Map();         // id de capa → entidades de OpenLayers, en el orden del GeoJSON
const pending = new Map();            // id de capa → promesa de descarga
const STYLE_KEY = 'cedesuLayerStyles';
/* Simbología al estilo de QGIS: Símbolo único, Categorizado, Graduado y Basado en reglas (lib/classify.js).
   Cada capa de referencia declara su simbología original (`symbology` en lib/datasets.js) en este mismo formato. */
const STYLE_FIELDS = ['color', 'fillColor', 'weight', 'opacity', 'fillOpacity', 'pointRadius', 'mode', 'field', 'classes',
  'classification', 'ramp', 'invert', 'precision', 'palette', 'hiddenClasses', 'hiddenCategories',
  'breaks', 'breaksField', 'labels', 'colors', 'rules', 'elseLabel', 'elseColor'];
const MODES = ['single', 'categorized', 'graduated', 'rules'];
const defaultStyle = {
  color: BRAND.navy700, fillColor: BRAND.navy700, weight: 1.5, opacity: 0.95, fillOpacity: 0.22, pointRadius: 5,
  mode: 'single', field: '', classes: 5, classification: 'equal', ramp: DEFAULT_RAMP, invert: false, precision: 0,
  palette: DEFAULT_PALETTE, hiddenClasses: [], hiddenCategories: [],
  breaks: null, breaksField: null, labels: null, colors: null, rules: null, elseLabel: 'Resto', elseColor: '#9aa3ad'
};
/* Cortes manuales: de 3 a 10 límites crecientes; los extremos pueden ser null (abiertos) */
const cleanBreaks = b => {
  if (!Array.isArray(b) || b.length < 3 || b.length > 10) return null;
  const nums = b.map((x, i) => ((i === 0 || i === b.length - 1) && x === null ? null : Number(x)));
  const fijos = nums.filter(x => x !== null);
  if (fijos.some(x => !Number.isFinite(x)) || fijos.some((x, i) => i > 0 && x <= fijos[i - 1])) return null;
  return nums;
};
const cleanTexts = (a, max) => (Array.isArray(a) && a.length <= max ? a.map(t => String(t ?? '').replace(/[\x00-\x1f]/g, ' ').slice(0, 80)) : null);
const cleanColors = (a, max) => (Array.isArray(a) && a.length <= max && a.every(c => /^#[0-9a-f]{6}$/i.test(c)) ? [...a] : null);
/* Reglas: hasta 20, cada una con etiqueta, color y una expresión regular corta que compile */
const cleanRules = r => {
  if (!Array.isArray(r) || !r.length || r.length > 20) return null;
  const out = r.map(x => ({
    label: String(x?.label ?? '').replace(/[\x00-\x1f]/g, ' ').slice(0, 60),
    color: /^#[0-9a-f]{6}$/i.test(x?.color) ? x.color : '#9aa3ad',
    pattern: typeof x?.pattern === 'string' ? x.pattern.slice(0, 80) : ''
  }));
  return out.every(x => x.label && x.pattern && compileRule(x.pattern)) ? out : null;
};
/* Estilo guardado de una capa, leído en el momento (otra pestaña o una sesión anterior pudo cambiarlo) */
const savedStyle = id => { const all = store.get(STYLE_KEY, {}); return all && typeof all === 'object' ? all[id] : null; };
const clamp = (x, a, b, d) => { const n = Number(x); return Number.isFinite(n) ? Math.max(a, Math.min(b, n)) : d; };
const isHex = c => typeof c === 'string' && /^#[0-9a-f]{6}$/i.test(c);
const cleanStyle = value => {
  const out = {};
  STYLE_FIELDS.forEach(k => {
    if (value && Object.prototype.hasOwnProperty.call(value, k)) out[k] = value[k];
  });
  const s = { ...defaultStyle, ...out };
  let mode = s.mode === 'density' ? 'graduated' : s.mode;   // «densidad» era el graduado anterior
  const breaks = cleanBreaks(s.breaks);
  const rules = cleanRules(s.rules);
  if (mode === 'rules' && !rules) mode = 'single';
  /* Los cortes manuales valen solo para el campo con el que se definieron (DEN en municipios): con otro campo
     se calcularían clases sin sentido, así que se vuelve a un método automático */
  const breaksField = breaks ? (typeof s.breaksField === 'string' && s.breaksField ? s.breaksField : String(s.field || '')) : null;
  const manual = s.classification === MANUAL && !!breaks && breaksField === s.field;
  return {
    ...s,
    mode: MODES.includes(mode) ? mode : 'single',
    breaks, breaksField, rules,
    labels: cleanTexts(s.labels, 9),
    colors: cleanColors(s.colors, 9),
    elseLabel: String(s.elseLabel || 'Resto').slice(0, 60),
    elseColor: isHex(s.elseColor) ? s.elseColor : '#9aa3ad',
    field: typeof s.field === 'string' ? s.field.slice(0, 120) : '',
    color: isHex(s.color) ? s.color : defaultStyle.color,
    fillColor: isHex(s.fillColor) ? s.fillColor : defaultStyle.fillColor,
    weight: clamp(s.weight, 0, 8, defaultStyle.weight),
    opacity: clamp(s.opacity, 0, 1, defaultStyle.opacity),
    fillOpacity: clamp(s.fillOpacity, 0, 1, defaultStyle.fillOpacity),
    pointRadius: clamp(s.pointRadius, 2, 20, defaultStyle.pointRadius),
    classification: manual ? MANUAL : Object.prototype.hasOwnProperty.call(METHODS, s.classification) ? s.classification : 'equal',
    classes: manual ? breaks.length - 1 : Math.round(clamp(s.classes, 2, 9, 5)),
    ramp: Object.prototype.hasOwnProperty.call(RAMPS, s.ramp) ? s.ramp : DEFAULT_RAMP,
    invert: !!s.invert,
    precision: Math.round(clamp(s.precision, 0, 4, 0)),
    palette: Object.prototype.hasOwnProperty.call(PALETTES, s.palette) ? s.palette : DEFAULT_PALETTE,
    hiddenClasses: Array.isArray(s.hiddenClasses) ? s.hiddenClasses.filter(Number.isInteger).slice(0, 9) : [],
    hiddenCategories: Array.isArray(s.hiddenCategories) ? s.hiddenCategories.map(String).slice(0, MAX_CATEGORIES + 1) : []
  };
};
/* El estilo local de una versión publicada pasa a la que la reemplaza (si esa aún no tiene uno propio) */
function moveSavedStyle(from, to) {
  const all = store.get(STYLE_KEY, {});
  if (!all || typeof all !== 'object' || !(from in all)) return;
  if (!(to in all)) all[to] = all[from];
  delete all[from];
  store.set(STYLE_KEY, all);
}
const persistStyle = (id, style) => {
  const all = store.get(STYLE_KEY, {});
  store.set(STYLE_KEY, { ...(all && typeof all === 'object' ? all : {}), [id]: style });
};

/* Modelo de la simbología: cortes, colores, etiquetas y recuentos. Se calcula una vez por capa y configuración. */
const modelCache = new WeakMap();   // geojson → Map(clave de configuración → modelo)
export function symbologyModel(e, config) {
  const features = e?.geojson?.features;
  const c = cleanStyle(config);
  if (!features || c.mode === 'single' || !c.field) return { mode: 'single' };
  const key = [c.mode, c.field, c.classes, c.classification, c.ramp, c.invert, c.precision, c.palette,
    JSON.stringify(c.breaks), JSON.stringify(c.labels), JSON.stringify(c.colors), JSON.stringify(c.rules), c.elseLabel, c.elseColor].join('|');
  let byConfig = modelCache.get(e.geojson);
  if (!byConfig) { byConfig = new Map(); modelCache.set(e.geojson, byConfig); }
  if (byConfig.has(key)) return byConfig.get(key);
  let model;
  if (c.mode === 'graduated') {
    const values = numericValues(features, c.field);
    const manual = c.classification === MANUAL && c.breaks;
    const breaks = manual ? manualBreaks(values, c.breaks) : classBreaks(values, c.classes, c.classification);
    const n = Math.max(0, breaks.length - 1);
    /* Con cortes manuales se conservan los colores y las etiquetas propios de la capa, si corresponden al número de clases */
    const colors = manual && c.colors?.length === n ? c.colors : rampColors(RAMPS[c.ramp].colors, n, c.invert);
    const labels = manual && c.labels?.length === n ? c.labels : classLabels(breaks, c.precision);
    model = {
      mode: 'graduated', breaks, values, colors, labels, counts: classCounts(values, breaks), histogram: histogram(values),
      sinValor: features.length - values.length
    };
  } else if (c.mode === 'rules') {
    const counts = ruleCounts(features, c.field, c.rules);
    model = {
      mode: 'rules',
      rules: [...c.rules, { label: c.elseLabel, color: c.elseColor, pattern: null }].map((r, i) => ({ ...r, count: counts[i] }))
    };
  } else {
    const all = categories(features, c.field);
    const list = all.slice(0, MAX_CATEGORIES);
    const palette = PALETTES[c.palette].colors;
    model = {
      mode: 'categorized', categories: list.map((cat, i) => ({ ...cat, color: paletteColor(palette, i) })),
      omitidas: all.length - list.length,
      /* Entidades de las categorías que no caben: se dibujan solo con el contorno */
      omitidasEntidades: all.slice(MAX_CATEGORIES).reduce((n, cat) => n + cat.count, 0)
    };
    model.colorOf = new Map(model.categories.map(cat => [cat.value, cat.color]));
  }
  byConfig.set(key, model);
  return model;
}

/* Niveles de detalle: una capa pesada puede declarar versiones más simplificadas de su geometría (`lod` en
   lib/datasets.js) para dibujarla con muchos menos vértices cuando el mapa está alejado. Cada nivel se usa solo si un
   píxel ya es más grande que lo que se simplificó, así que no se nota; la entidad, sus atributos y la consulta por clic
   no cambian. Si un nivel no carga, se dibuja la geometría completa. */
const lodGeoms = new WeakMap();    // entidad → [geometría de cada nivel]
const lodStyles = new WeakMap();   // estilo → [el mismo estilo dibujando la geometría de cada nivel]
function lodStyle(s, i) {
  let v = lodStyles.get(s);
  if (!v) { v = []; lodStyles.set(s, v); }
  if (!v[i]) { v[i] = s.clone(); v[i].setGeometry(f => lodGeoms.get(f)?.[i] || f.getGeometry()); }
  return v[i];
}
function lodLevel(e, f, res) {
  const niveles = e.def?.lod;
  if (!niveles || !lodGeoms.has(f)) return -1;
  return niveles.findIndex(n => res > n.minResolution);
}
const styleFnOf = e => (f, res) => {
  const s = layerStyle(e, f.getProperties());
  if (!s) return s;
  const i = lodLevel(e, f, res);
  return i >= 0 && lodGeoms.get(f)[i] ? lodStyle(s, i) : s;
};
async function loadLod(e, feats) {
  const fmt = new GeoJSON();
  const opts = { dataProjection: 'EPSG:4326', featureProjection: 'EPSG:3857' };
  const niveles = await Promise.all(e.def.lod.map(n => fetch(n.url).then(r => (r.ok ? r.json() : null)).catch(() => null)));
  niveles.forEach((gj, i) => {
    if (gj?.features?.length !== feats.length) return;   // otro archivo u otro orden: ese nivel no se usa
    gj.features.forEach((x, k) => {
      try {
        const g = fmt.readGeometry(x.geometry, opts);
        const lista = lodGeoms.get(feats[k]) || [];
        lista[i] = g;
        lodGeoms.set(feats[k], lista);
      } catch { /* geometría ilegible: esa entidad usa la completa */ }
    });
  });
  e.olLayer.changed();
}

function layerStyle(e, props) {
  const base = e.def?.style ? e.def.style(props) : { ...defaultStyle };
  const custom = e.styleConfig;
  if (!custom) return vectorStyle(base);
  const comun = { ...base, color: custom.color, weight: Number(custom.weight), opacity: Number(custom.opacity), fillOpacity: Number(custom.fillOpacity), pointRadius: custom.pointRadius };
  if (custom.mode === 'single' || !custom.field) return vectorStyle({ ...comun, fillColor: custom.fillColor }, custom.fillColor);
  const model = symbologyModel(e, custom);
  let fill = null;
  if (model.mode === 'graduated') {
    const i = classOf(props?.[custom.field], model.breaks);
    if (i >= 0 && custom.hiddenClasses.includes(i)) return null;      // clase desmarcada: no se dibuja
    fill = i >= 0 ? model.colors[i] : null;
  } else if (model.mode === 'categorized') {
    const k = categoryKey(props?.[custom.field]);
    if (custom.hiddenCategories.includes(k)) return null;
    fill = model.colorOf.get(k) || null;
  } else if (model.mode === 'rules') {
    const regla = model.rules[ruleIndex(props?.[custom.field], custom.rules)];
    if (custom.hiddenCategories.includes(regla.label)) return null;
    fill = regla.color;
  }
  /* Sin valor (o fuera de las categorías listadas): solo el contorno, para que la entidad siga visible e identificable */
  if (!fill) return vectorStyle({ ...comun, fillColor: BRAND.lineStrong, fillOpacity: 0.05 }, BRAND.lineStrong);
  return vectorStyle({ ...comun, fillColor: fill }, fill);
}
/* Campos de la capa: todos (Categorizado) o solo los numéricos (Graduado) */
export const styleFields = (e, onlyNumeric = true) => {
  const features = e?.geojson?.features || [];
  const keys = [...new Set(features.slice(0, 500).flatMap(f => Object.keys(f.properties || {})))];
  return onlyNumeric ? keys.filter(k => isNumericField(features, k)) : keys;
};
/* Simbología original de la capa: la que guardó la administración para una capa publicada, la que declara su
   definición o, en las capas de la sesión, la inicial */
export const originalStyleOf = e => cleanStyle(e?.serverStyle || e?.def?.symbology || e?.originalStyle || defaultStyle);
/* La que se está usando: la editada si existe; si no, la original. Así el panel abre con lo que se ve en el mapa. */
export const styleConfigOf = e => (e?.styleConfig ? cleanStyle(e.styleConfig) : originalStyleOf(e));
export const hasCustomStyle = e => !!e?.styleConfig && ((e.kind !== 'session' && !e.serverStyle) || JSON.stringify(cleanStyle(e.styleConfig)) !== JSON.stringify(originalStyleOf(e)));

/* Los estudios del lote que aún no son capa del mapa («lote:c1») se resuelven con el mismo formato de ficha */
export const entryById = id => layers.entries.find(e => e.id === id) || studyEntry(id);
export const metaOf = id => entryById(id)?.metaRecord;

/* ---------------- registro de los datos de prueba ---------------- */
export function registerDatasets() {
  if (layers.entries.length) return;
  DATASETS.forEach(def => {
    layers.entries.push({
      id: def.id, kind: 'dataset', group: 'pruebas', name: def.name, visible: def.visible, loading: false, error: null,
      sym: def.sym, def: markRaw(def), metaRecord: { ...def.meta }, geojson: null, count: 0, edited: false, hidden: false,
      styleConfig: savedStyle(def.id) ? cleanStyle(savedStyle(def.id)) : null, olLayer: markRaw(createVectorLayer({ id: def.id, zIndex: def.zIndex, visible: def.visible, style: () => null }))
    });
    const e = layers.entries[layers.entries.length - 1];
    e.olLayer.setStyle(styleFnOf(e));
  });
  /* Cambios que un administrador hizo antes en este navegador */
  const edits = store.get(EDITS_KEY, {});
  const hidden = store.get(HIDDEN_KEY, []);
  layers.entries.filter(e => e.kind === 'dataset').forEach(e => {
    if (edits && typeof edits === 'object' && edits[e.id] && typeof edits[e.id] === 'object') applyEdit(e, edits[e.id]);
    if (Array.isArray(hidden) && hidden.includes(e.id)) hideEntry(e);
  });
}

/* ---------------- capas publicadas por el servicio de publicación ----------------
   Las aprobadas y publicadas en la pantalla Revisión. Las de acceso «Interna» solo llegan con sesión,
   así que la lista se vuelve a pedir al iniciar o cerrar sesión. */
const PUB_COLORS = ['#1f6f8b', '#b5523b', '#5a7d2a', '#7a4f9a', '#a8741a', '#2f5d9b'];
let pubSeq = 0;

const PUB_FORMATS = { shp: 'Shapefile', zip: 'Shapefile en ZIP', kmz: 'KMZ', geojson: 'GeoJSON', kml: 'KML', gpx: 'GPX', csv: 'CSV', xlsx: 'Excel' };

function publishedMeta(c) {
  const s = c.estudio || {};
  return {
    id: `CEDESU-${c.id.slice(0, 8).toUpperCase()}`, cat: 'Capa publicada', estatus: 'Publicada', tipo: 'Vector',
    temas: s.sTheme || '—', resumen: s.sDesc || 'Sin descripción.', pub: s.sDate || '', act: (c.actualizada || '').slice(0, 10),
    escala: '—', res: '—', crs: c.crs || '—', bbox: c.bbox, formato: PUB_FORMATS[c.formato] || c.formato || '—', tam: '—', lic: s.sLic || '—',
    palabras: String(s.sKeywords || '').split(',').map(x => x.trim()).filter(Boolean),
    resp: s.sResp || '—', fuente: s.sSource || s.sResp || '—', linaje: s.sLineage || '—',
    access: `${s.sAccess || 'Sin clasificar'} · publicada el ${(c.publicada || '').slice(0, 10)}`, attrs: [],
    version: c.version || 1, versiones: c.versiones || []
  };
}

function publishedEntry(c) {
  const color = PUB_COLORS[pubSeq++ % PUB_COLORS.length];
  const def = {
    id: `pub:${c.id}`, remote: true, name: c.nombre, url: apiHref(`capas/${c.id}.geojson`), visible: false, zIndex: 420 + pubSeq,
    sym: { t: 'poly', c: color, f: `${color}33` }, label: null,
    style: () => ({ color, weight: 1.4, opacity: 0.95, fillColor: color, fillOpacity: 0.22 }),
    symbology: { mode: 'single', color, fillColor: color, weight: 1.4, opacity: 0.95, fillOpacity: 0.22 },
    tip: p => { const k = Object.keys(p).find(x => x !== 'geometry' && /nom|name|municipio|clave|tipo|id/i.test(x)) || Object.keys(p).find(x => x !== 'geometry'); return k ? `${k}: ${p[k]}` : c.nombre; },
    meta: publishedMeta(c)
  };
  const e = {
    id: def.id, kind: 'dataset', remote: true, layerKey: c.layerKey || '', group: 'publicadas', name: def.name, visible: false, loading: false, error: null,
    sym: def.sym, def: markRaw(def), metaRecord: { ...def.meta }, geojson: null, count: c.entidades || 0, edited: false, hidden: false,
    // La simbología del servidor es la de todos; la que alguien guardó en su navegador va por encima
    serverStyle: c.simbologia && typeof c.simbologia === 'object' ? cleanStyle(c.simbologia) : null,
    styleConfig: null, olLayer: markRaw(createVectorLayer({ id: def.id, zIndex: def.zIndex, visible: false, style: () => null }))
  };
  const local = savedStyle(def.id);
  e.styleConfig = local ? cleanStyle(local) : e.serverStyle;
  e.olLayer.setStyle(styleFnOf(e));
  return e;
}

/* Las peticiones se encadenan: iniciar sesión mientras se pide la lista no duplica capas */
let pubQueue = Promise.resolve();
export const loadPublished = () => (pubQueue = pubQueue.then(syncPublished, syncPublished));

async function syncPublished() {
  let list;
  if (hasApi()) {
    try { list = (await api('/capas', { quiet401: true })).capas || []; }
    catch { return; }   // sin servidor: el mapa sigue con los datos de prueba
  } else {
    try {
      const reviewDemo = await loadReviewDemo();
      list = (reviewDemo.publishedList() || []).map(c => ({
        id: c.id,
        nombre: c.titulo,
        entidades: c.entidades,
        publicada: c.publicada,
        estudio: c.estudio,
        crs: c.crs,
        bbox: c.bbox,
        layerKey: c.layerKey,
        version: c.version,
        simbologia: c.simbologia || null,
        versiones: reviewDemo.versions(c.layerKey)
      }));
    } catch { list = []; }
  }
  const keep = new Set(list.map(c => `pub:${c.id}`));
  const replaced = new Map();   // clave de la capa → versión que se va: su estilo local y si estaba encendida pasan a la nueva
  layers.entries.filter(e => e.remote && !keep.has(e.id)).forEach(e => {
    if (e.layerKey) replaced.set(e.layerKey, { id: e.id, visible: e.visible });
    removeLayer(e.olLayer);
    featuresOf.delete(e.id);
    if (layers.selected === e.id) { layers.selected = null; layers.feature = null; }
    layers.entries.splice(layers.entries.indexOf(e), 1);
  });
  list.forEach(c => {
    if (layers.entries.some(e => e.id === `pub:${c.id}`)) return;
    const prev = replaced.get(c.layerKey);
    if (prev) moveSavedStyle(prev.id, `pub:${c.id}`);
    const e = publishedEntry(c);
    layers.entries.push(e);
    addLayer(e.olLayer);   // si el mapa aún no existe, initMap la añade con las demás
    if (prev?.visible) toggleLayer(e.id, true);
  });
}
onSessionStart(() => loadPublished());
onSessionEnd(() => loadPublished());

/* ---------------- fichas de los conjuntos de prueba: edición local (solo administración) ----------------
   No hay servidor de publicación: lo editado se guarda en este navegador y nunca cambia el archivo de datos.
   Ocultar un conjunto lo quita del catálogo, del mapa y del buscador; se puede restaurar. */
const EDITS_KEY = 'cedesuDatasetEdits';
const HIDDEN_KEY = 'cedesuHiddenDatasets';
const META_OF_FIELD = [['sTheme', 'temas'], ['sDate', 'pub'], ['sResp', 'resp'], ['sSource', 'fuente'], ['sLic', 'lic'], ['sAccess', 'access'], ['sDesc', 'resumen'], ['sLineage', 'linaje']];
const clip = (v, n) => String(v ?? '').replace(/[\u0000-\u001F\u007F\u202A-\u202E\u2066-\u2069]/g, ' ').trim().slice(0, n);

function applyEdit(e, edit) {
  const title = clip(edit.sTitle, 200);
  if (title) e.name = title;
  // El formulario solo acepta fechas completas: una fecha de solo año-mes («2020-08») se conserva si llega vacía
  const mesSolo = /^\d{4}-\d{2}$/.test(e.metaRecord.pub || '') && !clip(edit.sDate, 20);
  META_OF_FIELD.forEach(([f, m]) => { if (typeof edit[f] === 'string' && !(f === 'sDate' && mesSolo)) e.metaRecord[m] = clip(edit[f], 2000); });
  if (typeof edit.sDate === 'string' && !mesSolo && !/^\d{4}-\d{2}-\d{2}$/.test(e.metaRecord.pub)) e.metaRecord.pub = '';
  if (typeof edit.sKeywords === 'string') e.metaRecord.palabras = edit.sKeywords.split(',').map(s => clip(s, 80)).filter(Boolean);
  e.edited = true;
}
function hideEntry(e) {
  e.hidden = true;
  e.visible = false;
  e.olLayer.setVisible(false);
  if (layers.selected === e.id) { layers.selected = null; layers.feature = null; }
}
const persistHidden = () => store.set(HIDDEN_KEY, layers.entries.filter(e => e.hidden).map(e => e.id));

/* Valores de la ficha en el formato del formulario de estudio */
export function datasetForm(id) {
  const e = entryById(id);
  if (!e || e.kind !== 'dataset') return null;
  const m = e.metaRecord;
  return {
    sTitle: e.name, sTheme: m.temas || '', sDate: /^\d{4}-\d{2}-\d{2}$/.test(m.pub || '') ? m.pub : '', sResp: m.resp || '', sSource: m.fuente || '',
    sLic: m.lic || '', sAccess: m.access || '', sDesc: m.resumen || '', sLineage: m.linaje || '', sKeywords: (m.palabras || []).join(', ')
  };
}

export function saveDatasetMeta(id, values) {
  const e = entryById(id);
  if (!session.admin || !e || e.kind !== 'dataset' || e.remote) return false;
  const edit = Object.fromEntries(['sTitle', ...META_OF_FIELD.map(x => x[0]), 'sKeywords'].map(k => [k, clip(values[k], k === 'sTitle' ? 200 : 2000)]));
  applyEdit(e, edit);
  const all = store.get(EDITS_KEY, {});
  store.set(EDITS_KEY, { ...(all && typeof all === 'object' ? all : {}), [id]: edit });
  return true;
}

export function resetDatasetMeta(id) {
  const e = entryById(id);
  if (!session.admin || !e?.def) return;
  e.name = e.def.name;
  e.metaRecord = { ...e.def.meta, attrs: e.metaRecord.attrs };
  e.edited = false;
  const all = store.get(EDITS_KEY, {});
  if (all && typeof all === 'object') { delete all[id]; store.set(EDITS_KEY, all); }
}

export async function hideDataset(id) {
  const e = entryById(id);
  if (!session.admin || !e || e.kind !== 'dataset' || e.remote) return false;
  const ok = await confirmAction({
    title: `Eliminar «${e.name}» del catálogo`,
    text: 'Se quitará del catálogo, del mapa y del buscador en este navegador. Es un conjunto de prueba: el archivo de datos no se borra y puedes restaurarlo desde el catálogo.',
    ok: 'Eliminar del catálogo', danger: true
  });
  if (!ok) return false;
  hideEntry(e);
  persistHidden();
  showToast('info', 'Conjunto eliminado del catálogo', `«${e.name}». Puedes restaurarlo desde el catálogo.`);
  return true;
}

export function restoreDatasets() {
  if (!session.admin) return;
  const back = layers.entries.filter(e => e.hidden);
  back.forEach(e => { e.hidden = false; toggleLayer(e.id, !!e.def?.visible); });
  persistHidden();
  if (back.length) showToast('success', back.length === 1 ? 'Conjunto restaurado' : `${back.length} conjuntos restaurados`, back.map(e => e.name).join(', '));
}

/* Estudios de los conjuntos de prueba, con lo que haya editado un administrador en este navegador */
/* Los estudios publicados van primero; después, los conjuntos de prueba */
export const studyList = () => layers.entries.filter(e => e.kind === 'dataset' && !e.hidden).sort((a, b) => !!b.remote - !!a.remote).map(e => {
  const m = e.metaRecord;
  return {
    id: e.id, title: e.name, theme: (m.temas || 'Sin tema').split(' · ')[0], date: (m.pub || '').slice(0, 7), desc: m.resumen, edited: e.edited, published: !!e.remote,
    facts: e.remote ? [m.formato, e.count ? `${e.count.toLocaleString('es-MX')} entidades` : '', m.lic].filter(x => x && x !== '—') : [m.formato, m.res].filter(Boolean)
  };
});

function fillSource(id, layer, geojson) {
  const feats = new GeoJSON().readFeatures(geojson, { dataProjection: 'EPSG:4326', featureProjection: 'EPSG:3857' });
  feats.forEach((f, i) => featureIndex.set(f, i));
  featuresOf.set(id, feats);
  layer.getSource().addFeatures(feats);
}

export function loadDataset(id) {
  const e = entryById(id);
  if (!e || e.kind !== 'dataset' || e.geojson) return Promise.resolve();
  if (pending.has(id)) return pending.get(id);
  e.loading = true;
  e.error = null;
  const done = startTask(`Cargando ${e.name}`);
  const p = (async () => {
    try {
      let gj;
      if (e.remote && !hasApi()) {
        const reviewDemo = await loadReviewDemo();
        gj = await reviewDemo.geometry(id.replace(/^pub:/, ''));
        if (!gj) throw new Error('No se encontró la geometría en el flujo de publicación.');
      } else {
        const r = await fetch(e.def.url);
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        gj = await r.json();
      }
      fillSource(id, e.olLayer, gj);
      if (e.def.lod?.length) loadLod(e, featuresOf.get(id));
      e.geojson = markRaw(gj);
      e.count = gj.features.length;
      e.olLayer.setStyle(styleFnOf(e));
      if (e.styleConfig) e.sym = legendSym(e, e.styleConfig);   // la leyenda refleja la simbología guardada
      const fields = Object.entries(gj.features[0]?.properties || {});
      e.metaRecord.attrs = fields.map(([k, v]) => [k, typeof v === 'number' ? (Number.isInteger(v) ? 'Entero' : 'Decimal') : 'Texto', 'Campo del archivo original']);
    } catch (err) {
      e.error = `No se pudo cargar (${err.message})`;
      e.visible = false;
      e.olLayer.setVisible(false);
      showToast('error', `No se cargó «${e.name}»`, `${err.message}. Revisa que exista ${e.def.url}.`);
    } finally {
      done();
      e.loading = false;
      pending.delete(id);
    }
  })();
  pending.set(id, p);
  return p;
}
export const loadVisibleDatasets = () => layers.entries.filter(e => e.kind === 'dataset' && e.visible && !e.hidden).forEach(e => loadDataset(e.id));

/* ---------------- visibilidad, orden y selección ---------------- */
export function toggleLayer(id, visible) {
  const e = entryById(id);
  if (!e) return;
  e.visible = visible;
  e.olLayer.setVisible(visible);
  if (visible) loadDataset(id);
}

export function toggleGroup(groupId) {
  const i = layers.collapsed.indexOf(groupId);
  if (i >= 0) layers.collapsed.splice(i, 1); else layers.collapsed.push(groupId);
  store.set('collapsedGroups', [...layers.collapsed]);
}

const SESSION_Z = 400;
function restackSession() {
  layers.entries.filter(e => e.kind === 'session').forEach((e, i) => e.olLayer.setZIndex(SESSION_Z + i));
}

export function moveLayer(id, dir) {
  const e = entryById(id);
  const same = layers.entries.filter(x => x.group === e.group);
  const swap = same[same.indexOf(e) + dir];
  if (!swap) return;
  const a = layers.entries.indexOf(e), b = layers.entries.indexOf(swap);
  [layers.entries[a], layers.entries[b]] = [layers.entries[b], layers.entries[a]];
  restackSession();
}

export function selectLayer(id) {
  layers.selected = id;
  layers.feature = null;
}

/* Tipo de símbolo según la geometría de la capa: polígono, línea o punto */
function geometryKind(e) {
  if (e.def?.sym?.t && e.def.sym.t !== 'ramp') return e.def.sym.t;
  const tipos = new Set((e.geojson?.features || []).slice(0, 200).map(f => f.geometry?.type || ''));
  if ([...tipos].some(t => /Polygon/.test(t))) return 'poly';
  if ([...tipos].some(t => /Line/.test(t))) return 'line';
  if ([...tipos].some(t => /Point/.test(t))) return 'point';
  return 'poly';
}

/* Símbolo de la capa en el panel de capas: la rampa o las categorías, o el color del símbolo único */
function legendSym(e, config) {
  const model = symbologyModel(e, config);
  if (model.mode === 'graduated' && model.colors.length) return { t: 'ramp', ramp: model.colors };
  if (model.mode === 'categorized' && model.categories.length) return { t: 'ramp', ramp: model.categories.slice(0, 8).map(c => c.color) };
  if (model.mode === 'rules') return { t: 'ramp', ramp: model.rules.filter(r => r.count).map(r => r.color) };
  return { t: geometryKind(e), c: config.color, f: `${config.fillColor}${Math.round(Math.min(1, config.fillOpacity + 0.1) * 255).toString(16).padStart(2, '0')}` };
}

/* Vuelve a la simbología original: las capas de referencia se dibujan otra vez con su estilo de origen */
export async function resetLayerStyle(id) {
  const e = entryById(id);
  if (!e) return false;
  const shared = e.remote && hasApi() && session.admin?.rol === 'admin';   // la administración la restablece para todos
  if (shared) {
    try { await api(`/capas/${encodeURIComponent(id.slice(4))}/estilo`, { method: 'PUT', json: { simbologia: null } }); }
    catch (err) { showToast('error', 'No se restableció la simbología', err.detalle || err.message); return false; }
    e.serverStyle = null;
  }
  if (e.kind === 'session') {
    e.styleConfig = cleanStyle(e.originalStyle);
    e.sym = legendSym(e, e.styleConfig);
  } else if (e.serverStyle) {                   // capa publicada con estilo del servidor: vuelve a ese
    e.styleConfig = e.serverStyle;
    e.sym = legendSym(e, e.styleConfig);
  } else {
    e.styleConfig = null;
    e.sym = e.def?.sym || e.sym;
  }
  const all = store.get(STYLE_KEY, {});
  if (all && typeof all === 'object' && id in all) { delete all[id]; store.set(STYLE_KEY, all); }
  e.olLayer.setStyle(styleFnOf(e));
  showToast('success', 'Simbología original restablecida', 'La capa vuelve a dibujarse como fue publicada.');
  return true;
}

export async function saveLayerStyle(id, values) {
  const e = entryById(id);
  if (!e) return false;
  const config = cleanStyle(values);
  e.styleConfig = config;
  e.sym = legendSym(e, config);
  persistStyle(id, config);
  e.olLayer.setStyle(styleFnOf(e));
  const shared = e.remote && hasApi() && session.admin?.rol === 'admin';   // solo la administración cambia el estilo para todos
  if (shared) {
    try {
      await api(`/capas/${encodeURIComponent(id.slice(4))}/estilo`, { method: 'PUT', json: { simbologia: config } });
      e.serverStyle = config;
      const all = store.get(STYLE_KEY, {});      // ya es la de todos: sin copia local que tape cambios futuros
      if (all && typeof all === 'object' && id in all) { delete all[id]; store.set(STYLE_KEY, all); }
    } catch (err) {
      showToast('error', 'Estilo guardado solo en este navegador', err.detalle || err.message);
      return false;
    }
  }
  showToast('success', 'Simbología actualizada', shared ? 'El estilo quedó guardado para la capa publicada.' : 'Se conservará en este navegador.');
  return true;
}

/* Tras una acción del usuario, abre el panel de propiedades en la pestaña indicada */
export function showProps(id, tab = 'info') {
  selectLayer(id);
  setDock('right', true);
  layers.tab = tab;
}

export function showFeature(id, feature) {
  const e = entryById(id);
  if (!e) return;
  selectLayer(id);
  const i = featureIndex.get(feature) ?? -1;
  const raw = e.geojson?.features[i];
  layers.feature = {
    layer: id, index: i, total: e.geojson?.features.length || 0,
    props: raw?.properties || {}, geomType: raw?.geometry?.type || feature.getGeometry()?.getType() || '—'
  };
  setDock('right', true);
  layers.tab = 'attrs';
}

export function focusFeature(id, index) {
  router.push('/');
  const f = featuresOf.get(id)?.[index];
  if (!f) return;
  if (!entryById(id)?.visible) toggleLayer(id, true); // el buscador también encuentra entidades de capas apagadas
  nextTick(() => flyToExtent(f.getGeometry().getExtent(), { maxZoom: 11 }));
  showFeature(id, f);
}

export async function zoomToLayer(id) {
  const e = entryById(id);
  if (!e) return;
  if (e.kind === 'dataset' && !e.geojson) { await loadDataset(id); if (!e.geojson) return; }
  const src = e.olLayer.getSource();
  const ext = src.getFeatures().length ? src.getExtent() : e.metaRecord.bbox ? bboxToExtent(e.metaRecord.bbox) : null;
  if (ext) flyToExtent(ext);
}

export function viewStudyOnMap(id) {
  if (typeof id === 'string' && id.startsWith('lote:')) {
    const shown = layers.entries.find(x => x.studyId === id.slice(5));
    if (!shown) { showToast('info', 'Esta capa aún no está en el mapa', 'Ábrela en Carga de datos y pulsa «Ver en el mapa».'); return; }
    id = shown.id;
  }
  router.push('/');
  const e = entryById(id);
  if (e && !e.visible) toggleLayer(id, true);
  selectLayer(id);
  if (!ui.mobile) setDock('right', true);
  nextTick(() => requestAnimationFrame(() => zoomToLayer(id)));
}

export function showLayerInfo(id) {
  if (!entryById(id)) return;
  if (!String(id).startsWith('lote:')) selectLayer(id);
  ui.metaId = id;
}

/* ---------------- capas de sesión (vista previa local, no publicada) ---------------- */
let sessionCounter = 0;
const PALETTE = [BRAND.navy700, '#e6ad00', '#b04a2f', '#2d6a4f', '#6b4fa0'];   // azul y oro UACAM primero

export function addSessionLayer(name, geojson, metaRecord, studyId = null) {
  const id = `sesion-${++sessionCounter}`;
  const color = PALETTE[(sessionCounter - 1) % PALETTE.length];
  const types = new Set(geojson.features.map(f => f.geometry?.type));
  const t = [...types].some(g => /Polygon/.test(g)) ? 'poly' : [...types].some(g => /Line/.test(g)) ? 'line' : 'point';
  const styleConfig = cleanStyle({ color, fillColor: color, weight: 2, fillOpacity: 0.22 });
  const layer = createVectorLayer({ id, zIndex: SESSION_Z + sessionCounter, style: () => null });
  fillSource(id, layer, geojson);
  addLayer(layer);
  const ext = transformExtent(layer.getSource().getExtent(), 'EPSG:3857', 'EPSG:4326'); // [oeste, sur, este, norte]
  metaRecord.bbox = [ext[1], ext[3], ext[0], ext[2]];
  layers.entries.push({
    id, kind: 'session', group: 'sesion', name, visible: true, loading: false, error: null,
    sym: { t, c: color, f: `${color}38` }, metaRecord, studyId, geojson: markRaw(geojson), count: geojson.features.length, styleConfig, originalStyle: styleConfig, olLayer: markRaw(layer)
  });
  const e = layers.entries[layers.entries.length - 1];
  layer.setStyle(styleFnOf(e));
  const k = layers.collapsed.indexOf('sesion');
  if (k >= 0) layers.collapsed.splice(k, 1);
  restackSession();
  return id;
}

/* Si se reemplaza el archivo de una capa que ya está en el mapa, se dibujan los datos nuevos */
export function refreshSessionData(studyId, geojson) {
  layers.entries.filter(e => e.studyId === studyId).forEach(e => {
    const src = e.olLayer.getSource();
    src.clear();
    featuresOf.delete(e.id);
    fillSource(e.id, e.olLayer, geojson);
    e.geojson = markRaw(geojson);
    e.count = geojson.features.length;
    if (src.getFeatures().length) {
      const ext = transformExtent(src.getExtent(), 'EPSG:3857', 'EPSG:4326');
      e.metaRecord = { ...e.metaRecord, bbox: [ext[1], ext[3], ext[0], ext[2]] };
    }
    if (layers.feature?.layer === e.id) layers.feature = null;
  });
}

export function removeSessionLayer(id, { silent = false } = {}) {
  const e = entryById(id);
  if (!e || e.kind !== 'session') return;
  removeLayer(e.olLayer);
  featuresOf.delete(id);
  layers.entries.splice(layers.entries.indexOf(e), 1);
  if (layers.selected === id) { layers.selected = null; layers.feature = null; }
  if (!silent) showToast('info', 'Capa de sesión quitada', e.name);
}

/* Si se edita el estudio de una capa que ya está en el mapa, su ficha se actualiza (la extensión sale de la geometría) */
onStudyChange(rec => {
  layers.entries.filter(e => e.studyId === rec.id).forEach(e => { e.metaRecord = { ...metaFromStudy(rec), bbox: e.metaRecord.bbox }; });
});

onStudyDeleted(id => layers.entries.filter(e => e.studyId === id).forEach(e => removeSessionLayer(e.id, { silent: true })));

/* ---------------- ficha: exportación y cita ---------------- */
const xml = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export function exportMeta(id) {
  const m = metaOf(id), e = entryById(id);
  if (!m || !e) return;
  const doc = `<?xml version="1.0" encoding="UTF-8"?>
<!-- Ficha generada por DeltaMap-CEDESU. -->
<metadatos perfil="ISO 19115 (simplificado)">
  <identificador>${xml(m.id)}</identificador>
  <titulo>${xml(e.name)}</titulo>
  <resumen>${xml(m.resumen)}</resumen>
  <tema>${xml(m.temas)}</tema>
  <responsable>${xml(m.resp)}</responsable>
  <fuente>${xml(m.fuente)}</fuente>
  <fechaPublicacion>${xml(m.pub)}</fechaPublicacion>
  <fechaActualizacion>${xml(m.act)}</fechaActualizacion>
  <escala>${xml(m.escala)}</escala>
  <sistemaReferencia>${xml(m.crs)}</sistemaReferencia>
  <ambitoGeografico>${xml(m.ambito || 'Estado de Campeche, México')}</ambitoGeografico>
  ${m.bbox ? `<extension sur="${m.bbox[0]}" norte="${m.bbox[1]}" oeste="${m.bbox[2]}" este="${m.bbox[3]}"/>` : '<extension calculada="no"/>'}
  <formato>${xml(m.formato)}</formato>
  <licencia>${xml(m.lic)}</licencia>
  <linaje>${xml(m.linaje)}</linaje>
  <palabrasClave>${(m.palabras || []).map(p => `<palabra>${xml(p)}</palabra>`).join('')}</palabrasClave>
</metadatos>`;
  downloadBlob(new Blob([doc], { type: 'application/xml' }), `${m.id}.xml`);
  showToast('success', 'Ficha exportada', `${m.id}.xml`);
}

export function copyCitation(id) {
  const m = metaOf(id), e = entryById(id);
  if (!m || !e) return;
  const text = `${m.resp} (${String(m.pub).slice(0, 4)}). ${e.name} [${m.tipo}]. Escala ${m.escala}. ${CONTACTO_CEDESU.org}. DeltaMap-CEDESU. ID ${m.id}.`;
  if (!navigator.clipboard) return showToast('error', 'No se pudo copiar', 'El navegador no permite acceder al portapapeles.');
  navigator.clipboard.writeText(text)
    .then(() => showToast('success', 'Cita copiada', text))
    .catch(() => showToast('error', 'No se pudo copiar', 'El navegador bloqueó el acceso al portapapeles.'));
}

/* ---------------- enlaces con el mapa ---------------- */
mapHooks.featureClick = (id, f) => showFeature(id, f);
mapHooks.featureTip = (id, f) => {
  const e = entryById(id);
  return e?.def?.tip ? e.def.tip(f.getProperties()) : '';
};

