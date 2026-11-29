/* Ajustes al estilo vectorial del mapa base (MapTiler) antes de dárselo a OpenLayers.
   Módulo sin dependencias del navegador para poder probarlo con node --test.

   ol-mapbox-style dibuja los textos con fuentes web y, si la del estilo no está en la página, la pide a un CDN
   (jsDelivr). La política de seguridad del sitio solo admite fuentes propias, así que se reescriben las fuentes del
   estilo a la tipografía que el sitio ya sirve, conservando el peso de cada una. */
export const FUENTE_DEL_SITIO = 'Inter Variable';

const PALABRAS_DE_PESO = new Set([
  'thin', 'hairline', 'ultra', 'extra', 'light', 'book', 'regular', 'normal', 'plain', 'roman', 'standard', 'medium',
  'semi', 'demi', 'bold', 'heavy', 'black', 'fat', 'poster', 'semibold', 'demibold', 'extrabold', 'extralight',
  'ultrabold', 'ultralight', 'italic', 'oblique'
]);
const OPERADORES = new Set(['literal', 'step', 'match', 'case', 'coalesce', 'interpolate', 'let', 'var', 'get', 'concat', 'format']);

/* «Metropolis Semi Bold Italic» → «Inter Variable Semi Bold»; sin peso, «… Regular».
   Se quita la cursiva: el sitio solo sirve Inter recta y, si se pidiera la cursiva, ol-mapbox-style la buscaría en un CDN. */
export function fuenteEquivalente(nombre, familia = FUENTE_DEL_SITIO) {
  const palabras = String(nombre).replace(/_/g, ' ').trim().split(/\s+/);
  let i = palabras.length;
  while (i > 1 && PALABRAS_DE_PESO.has(palabras[i - 1].toLowerCase())) i--;
  const sufijo = palabras.slice(i).filter(p => !/^(italic|oblique)$/i.test(p));
  return `${familia} ${sufijo.length ? sufijo.join(' ') : 'Regular'}`;
}

/* Una pila de fuentes es una lista de nombres («Noto Sans Bold», «noto_sans_bold»); un operador de expresión
   («zoom», «literal», «get»…) va en minúsculas y sin espacios. */
const pareceFuente = x => typeof x === 'string' && !OPERADORES.has(x) && /[A-Z\s_]/.test(x);
const esPilaDeFuentes = v => Array.isArray(v) && v.length > 0 && v.every(pareceFuente);

function reescribir(valor, familia) {
  if (esPilaDeFuentes(valor)) return [...new Set(valor.map(f => fuenteEquivalente(f, familia)))];
  if (Array.isArray(valor)) return valor.map(v => reescribir(v, familia));
  return valor;
}

/* Copia del estilo con todas las `text-font` reescritas a la familia del sitio. No toca nada más. */
export function adaptarFuentes(estilo, familia = FUENTE_DEL_SITIO) {
  const copia = structuredClone(estilo);
  for (const capa of copia.layers || []) {
    if (capa.layout && capa.layout['text-font'] !== undefined) {
      capa.layout['text-font'] = reescribir(capa.layout['text-font'], familia);
    }
  }
  return copia;
}

/* URL del estilo de MapTiler. La clave viaja en el navegador (no es secreta) y se restringe por origen en MapTiler. */
export const urlDelEstilo = (id, clave) =>
  `https://api.maptiler.com/maps/${encodeURIComponent(id)}/style.json?key=${encodeURIComponent(clave)}`;
