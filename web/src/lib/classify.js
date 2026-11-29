/* Clasificación de valores para la simbología, con los mismos métodos que QGIS (Graduado y Categorizado).
   Módulo puro, sin dependencias del navegador: lo usan stores/layers.js y el panel de simbología, y se prueba con
   node --test. */

/* ---------------- rampas de color ---------------- */
/* Rampas secuenciales y divergentes (ColorBrewer y Viridis), de claro a oscuro. */
export const RAMPS = {
  verdes: { label: 'Verdes', colors: ['#f7fcf5', '#c7e9c0', '#74c476', '#238b45', '#00441b'] },
  azules: { label: 'Azules', colors: ['#f7fbff', '#c6dbef', '#6baed6', '#2171b5', '#08306b'] },
  rojos: { label: 'Rojos', colors: ['#fff5f0', '#fcbba1', '#fb6a4a', '#cb181d', '#67000d'] },
  naranjas: { label: 'Naranjas', colors: ['#fff5eb', '#fdd0a2', '#fd8d3c', '#d94801', '#7f2704'] },
  morados: { label: 'Morados', colors: ['#fcfbfd', '#dadaeb', '#9e9ac8', '#6a51a3', '#3f007d'] },
  amarilloVerdeAzul: { label: 'Amarillo-verde-azul', colors: ['#ffffcc', '#a1dab4', '#41b6c4', '#2c7fb8', '#253494'] },
  amarilloRojo: { label: 'Amarillo-naranja-rojo', colors: ['#ffffb2', '#fecc5c', '#fd8d3c', '#f03b20', '#bd0026'] },
  viridis: { label: 'Viridis', colors: ['#440154', '#3b528b', '#21918c', '#5ec962', '#fde725'] },
  magma: { label: 'Magma', colors: ['#000004', '#51127c', '#b73779', '#fc8961', '#fcfdbf'] },
  espectral: { label: 'Espectral (divergente)', colors: ['#d7191c', '#fdae61', '#ffffbf', '#abdda4', '#2b83ba'] },
  rojoAzul: { label: 'Rojo-azul (divergente)', colors: ['#ca0020', '#f4a582', '#f7f7f7', '#92c5de', '#0571b0'] }
};
export const DEFAULT_RAMP = 'amarilloVerdeAzul';

/* Paletas cualitativas para Categorizado (una entrada por categoría; se repiten si hay más). */
export const PALETTES = {
  qgis: { label: 'Aleatoria (tipo QGIS)', colors: ['#e15759', '#4e79a7', '#59a14f', '#f28e2b', '#b07aa1', '#76b7b2', '#edc948', '#ff9da7', '#9c755f', '#bab0ac'] },
  set2: { label: 'Suave (Set2)', colors: ['#66c2a5', '#fc8d62', '#8da0cb', '#e78ac3', '#a6d854', '#ffd92f', '#e5c494', '#b3b3b3'] },
  pares: { label: 'Pares (Paired)', colors: ['#a6cee3', '#1f78b4', '#b2df8a', '#33a02c', '#fb9a99', '#e31a1c', '#fdbf6f', '#ff7f00', '#cab2d6', '#6a3d9a', '#ffff99', '#b15928'] },
  oscura: { label: 'Oscura (Dark2)', colors: ['#1b9e77', '#d95f02', '#7570b3', '#e7298a', '#66a61e', '#e6ab02', '#a6761d', '#666666'] }
};
export const DEFAULT_PALETTE = 'qgis';

const hexToRgb = h => {
  const s = h.replace('#', '');
  const n = parseInt(s.length === 3 ? s.replace(/./g, c => c + c) : s, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};
const rgbToHex = ([r, g, b]) => '#' + [r, g, b].map(v => Math.round(v).toString(16).padStart(2, '0')).join('');

/* n colores repartidos a lo largo de la rampa (interpolación lineal en RGB) */
export function rampColors(colors, n, invert = false) {
  const base = invert ? [...colors].reverse() : colors;
  if (n <= 1) return [base[base.length - 1]];
  return Array.from({ length: n }, (_, i) => {
    const t = (i / (n - 1)) * (base.length - 1);
    const a = Math.floor(t), b = Math.min(base.length - 1, a + 1), f = t - a;
    const ca = hexToRgb(base[a]), cb = hexToRgb(base[b]);
    return rgbToHex(ca.map((v, k) => v + (cb[k] - v) * f));
  });
}

/* ---------------- valores ---------------- */
export const numericValues = (features, field) =>
  features.map(f => Number(f?.properties?.[field])).filter(v => Number.isFinite(v)).sort((a, b) => a - b);

/* Un campo es numérico si todos sus valores no vacíos son números */
export function isNumericField(features, field) {
  let any = false;
  for (const f of features) {
    const v = f?.properties?.[field];
    if (v === null || v === undefined || v === '') continue;
    if (!Number.isFinite(Number(v)) || typeof v === 'boolean') return false;
    any = true;
  }
  return any;
}

/* ---------------- métodos de clasificación ---------------- */
export const METHODS = {
  equal: 'Intervalo igual',
  quantile: 'Cuantil (recuento igual)',
  jenks: 'Cortes naturales (Jenks)',
  stddev: 'Desviación estándar',
  pretty: 'Cortes redondeados'
};

const uniq = a => a.filter((v, i) => i === 0 || v !== a[i - 1]);

function equalBreaks(v, k) {
  const min = v[0], max = v[v.length - 1], step = (max - min) / k;
  return Array.from({ length: k + 1 }, (_, i) => (i === k ? max : min + step * i));
}

function quantileBreaks(v, k) {
  const n = v.length;
  const out = [v[0]];
  for (let i = 1; i < k; i++) {
    const pos = (i / k) * (n - 1);
    const a = Math.floor(pos), f = pos - a;
    out.push(v[a] + (v[Math.min(n - 1, a + 1)] - v[a]) * f);
  }
  out.push(v[n - 1]);
  return out;
}

/* Fisher-Jenks: minimiza la varianza dentro de cada clase. Con muchos valores trabaja sobre una muestra regular
   (QGIS hace lo mismo) para que el cálculo sea inmediato. */
export const JENKS_SAMPLE = 3000;
function jenksBreaks(all, k) {
  let v = all;
  if (v.length > JENKS_SAMPLE) {
    const step = (v.length - 1) / (JENKS_SAMPLE - 1);
    v = Array.from({ length: JENKS_SAMPLE }, (_, i) => all[Math.round(i * step)]);
  }
  const n = v.length;
  const lower = Array.from({ length: n + 1 }, () => new Array(k + 1).fill(0));
  const variance = Array.from({ length: n + 1 }, () => new Array(k + 1).fill(Infinity));
  for (let j = 1; j <= k; j++) { lower[1][j] = 1; variance[1][j] = 0; }
  for (let l = 2; l <= n; l++) {
    let s1 = 0, s2 = 0, w = 0, vv = 0;
    for (let m = 1; m <= l; m++) {
      const i3 = l - m + 1, val = v[i3 - 1];
      s2 += val * val; s1 += val; w++;
      vv = s2 - (s1 * s1) / w;
      const i4 = i3 - 1;
      if (i4 !== 0) {
        for (let j = 2; j <= k; j++) {
          if (variance[l][j] >= vv + variance[i4][j - 1]) {
            lower[l][j] = i3;
            variance[l][j] = vv + variance[i4][j - 1];
          }
        }
      }
    }
    lower[l][1] = 1;
    variance[l][1] = vv;
  }
  const out = new Array(k + 1);
  out[k] = all[all.length - 1];
  out[0] = all[0];
  let count = n;
  for (let j = k; j >= 2; j--) {
    const id = lower[count][j] - 2;
    out[j - 1] = v[id];
    count = lower[count][j] - 1;
  }
  return out;
}

/* Clases de una desviación estándar centradas en la media; las de los extremos llegan al mínimo y al máximo */
function stddevBreaks(v, k) {
  const n = v.length, mean = v.reduce((s, x) => s + x, 0) / n;
  const sd = Math.sqrt(v.reduce((s, x) => s + (x - mean) ** 2, 0) / n) || 1;
  const internos = [];
  for (let i = 1; i < k; i++) {
    const b = mean + (i - k / 2) * sd;
    if (b > v[0] && b < v[n - 1]) internos.push(b);
  }
  return [v[0], ...internos, v[n - 1]];
}

/* Paso «redondo» (1, 2, 2.5 o 5 por potencia de 10), como las clases de cortes redondeados de QGIS */
function niceStep(range, k) {
  const raw = range / k, p = 10 ** Math.floor(Math.log10(raw)), r = raw / p;
  return (r <= 1 ? 1 : r <= 2 ? 2 : r <= 2.5 ? 2.5 : r <= 5 ? 5 : 10) * p;
}
function prettyBreaks(v, k) {
  const min = v[0], max = v[v.length - 1];
  const step = niceStep(max - min, k);
  const start = Math.floor(min / step) * step;
  const out = [];
  for (let b = start; b < max + step / 2; b += step) out.push(Number(b.toPrecision(12)));
  if (out[out.length - 1] < max) out.push(Number((out[out.length - 1] + step).toPrecision(12)));
  return out;
}

/* Cortes de clase: k + 1 límites crecientes (o menos si los datos no dan para tantas clases) */
export function classBreaks(sortedValues, k, method = 'equal') {
  const v = sortedValues;
  if (!v.length) return [];
  if (v[0] === v[v.length - 1]) return [v[0], v[0]];
  const n = Math.max(1, Math.min(k, uniq(v).length));
  const fn = { equal: equalBreaks, quantile: quantileBreaks, jenks: jenksBreaks, stddev: stddevBreaks, pretty: prettyBreaks }[method] || equalBreaks;
  return uniq(fn(v, n));
}

/* Índice de clase de un valor (el último intervalo incluye el máximo); -1 si no es un número */
export function classOf(value, breaks) {
  const x = Number(value);
  if (!Number.isFinite(x) || breaks.length < 2) return -1;
  if (x < breaks[0] || x > breaks[breaks.length - 1]) return -1;
  for (let i = 1; i < breaks.length; i++) if (x <= breaks[i]) return i - 1;
  return breaks.length - 2;
}

export const fmtNumber = (x, precision) =>
  Number(x).toLocaleString('es-MX', { minimumFractionDigits: precision, maximumFractionDigits: precision });

/* Leyenda de cada clase, «a – b», con la precisión indicada */
export const classLabels = (breaks, precision = 0) =>
  breaks.slice(1).map((b, i) => `${fmtNumber(breaks[i], precision)} – ${fmtNumber(b, precision)}`);

/* Recuento de valores por clase */
export function classCounts(sortedValues, breaks) {
  const counts = new Array(Math.max(0, breaks.length - 1)).fill(0);
  sortedValues.forEach(x => { const i = classOf(x, breaks); if (i >= 0) counts[i]++; });
  return counts;
}

/* Histograma de los valores en `bins` intervalos iguales */
export function histogram(sortedValues, bins = 24) {
  if (!sortedValues.length) return { min: 0, max: 0, counts: [] };
  const min = sortedValues[0], max = sortedValues[sortedValues.length - 1];
  const counts = new Array(bins).fill(0);
  const w = (max - min) / bins || 1;
  sortedValues.forEach(x => { counts[Math.min(bins - 1, Math.floor((x - min) / w))]++; });
  return { min, max, counts };
}

/* ---------------- cortes manuales (simbología original de una capa) ---------------- */
export const MANUAL = 'manual';
export const MANUAL_LABEL = 'Manual (original de la capa)';

/* Cortes fijos de la capa. Los extremos abiertos (null) se cierran con el mínimo y el máximo de los datos, para que
   «menos de 10» y «500 o más» incluyan todos los valores. */
export function manualBreaks(sortedValues, breaks) {
  const out = breaks.map(Number);
  const lo = sortedValues.length ? sortedValues[0] : 0, hi = sortedValues.length ? sortedValues[sortedValues.length - 1] : 0;
  if (breaks[0] === null || breaks[0] === undefined) out[0] = Math.min(lo, out[1]);
  const last = breaks.length - 1;
  if (breaks[last] === null || breaks[last] === undefined) out[last] = Math.max(hi, out[last - 1]);
  return out;
}

/* ---------------- reglas (simbología basada en reglas) ---------------- */
/* Cada regla es { label, color, pattern }: la entidad toma la primera regla cuya expresión regular coincide con el
   valor del campo; si ninguna coincide, va a «resto». */
const reglaCache = new Map();
export function compileRule(pattern) {
  if (reglaCache.has(pattern)) return reglaCache.get(pattern);
  let re = null;
  try { re = new RegExp(pattern); } catch { re = null; }
  reglaCache.set(pattern, re);
  return re;
}
export function ruleIndex(value, rules) {
  const texto = value === null || value === undefined ? '' : String(value);
  for (let i = 0; i < rules.length; i++) {
    const re = compileRule(rules[i].pattern);
    if (re && re.test(texto)) return i;
  }
  return rules.length;   // resto
}
export function ruleCounts(features, field, rules) {
  const counts = new Array(rules.length + 1).fill(0);
  features.forEach(f => { counts[ruleIndex(f?.properties?.[field], rules)]++; });
  return counts;
}

/* ---------------- categorías ---------------- */
export const MAX_CATEGORIES = 100;
export const EMPTY_CATEGORY = '(sin valor)';
export const categoryKey = v => (v === null || v === undefined || v === '' ? EMPTY_CATEGORY : String(v));

/* Valores únicos de un campo con su recuento, ordenados por valor (números como números) */
export function categories(features, field) {
  const counts = new Map();
  features.forEach(f => { const k = categoryKey(f?.properties?.[field]); counts.set(k, (counts.get(k) || 0) + 1); });
  const keys = [...counts.keys()];
  const numeric = keys.every(k => k === EMPTY_CATEGORY || Number.isFinite(Number(k)));
  keys.sort((a, b) => {
    if (a === EMPTY_CATEGORY) return 1;
    if (b === EMPTY_CATEGORY) return -1;
    return numeric ? Number(a) - Number(b) : a.localeCompare(b, 'es');
  });
  return keys.map(value => ({ value, count: counts.get(value) }));
}

/* Color de la categoría i: primero los de la paleta; después, colores distintos repartidos por el círculo cromático
   (ángulo áureo), para que dos categorías no compartan color aunque haya muchas */
export function paletteColor(palette, i) {
  if (i < palette.length) return palette[i];
  const h = ((i - palette.length) * 137.508 + 23) % 360;
  const l = [52, 40, 64][i % 3], sat = [62, 70, 55][(i >> 1) % 3];
  const a = (sat / 100) * Math.min(l / 100, 1 - l / 100);
  const f = n => {
    const k = (n + h / 30) % 12;
    return Math.round(255 * (l / 100 - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)))).toString(16).padStart(2, '0');
  };
  return `#${f(0)}${f(8)}${f(4)}`;
}
