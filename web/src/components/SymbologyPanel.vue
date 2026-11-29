<script setup>
/* Simbología de una capa al estilo de QGIS: Símbolo único, Categorizado y Graduado.
   Se edita un borrador; la tabla de clases y el histograma se recalculan al momento y «Aplicar» lo guarda. */
import { ref, computed, watch } from 'vue';
import Icon from './Icon.vue';
import { styleConfigOf, styleFields, saveLayerStyle, symbologyModel } from '../stores/layers.js';
import { RAMPS, PALETTES, METHODS, rampColors, fmtNumber, MAX_CATEGORIES } from '../lib/classify.js';

const props = defineProps({ entry: { type: Object, required: true } });

const MODES = [['single', 'Símbolo único', 'square'], ['categorized', 'Categorizado', 'list'], ['graduated', 'Graduado', 'bar-chart']];
const draft = ref(styleConfigOf(props.entry));
const saving = ref(false);
const rampOpen = ref(false);
const paletteOpen = ref(false);

const loaded = computed(() => !!props.entry.geojson);
const numericFields = computed(() => styleFields(props.entry, true));
const allFields = computed(() => styleFields(props.entry, false));
const model = computed(() => symbologyModel(props.entry, draft.value));
const dirty = computed(() => JSON.stringify(draft.value) !== JSON.stringify(styleConfigOf(props.entry)));

watch(() => props.entry.id, () => { draft.value = styleConfigOf(props.entry); });
/* Al cambiar de modo, propone un campo válido; al cambiar la clasificación, las clases ocultas ya no corresponden */
/* Campo propuesto al cambiar de modo: el primero que realmente varía (un identificador constante no sirve para
   clasificar). En Categorizado se prefiere uno con pocas categorías. */
const distinct = f => new Set((props.entry.geojson?.features || []).map(x => x.properties?.[f])).size;
function proposeField(mode) {
  const fields = mode === 'graduated' ? numericFields.value : allFields.value;
  const varying = fields.filter(f => distinct(f) > 1);
  if (mode === 'categorized') return varying.find(f => distinct(f) <= MAX_CATEGORIES) || varying[0] || fields[0] || '';
  return varying[0] || fields[0] || '';
}
watch(() => draft.value.mode, mode => {
  const fields = mode === 'graduated' ? numericFields.value : allFields.value;
  if (mode !== 'single' && !fields.includes(draft.value.field)) draft.value.field = proposeField(mode);
  /* Una capa clasificada se lee por el color del relleno: con la transparencia del símbolo único casi no se distingue */
  if (mode !== 'single' && draft.value.fillOpacity < 0.6) draft.value.fillOpacity = 0.75;
});
watch(() => [draft.value.field, draft.value.classes, draft.value.classification, draft.value.mode].join('|'), () => {
  draft.value.hiddenClasses = [];
  if (draft.value.mode !== 'categorized') draft.value.hiddenCategories = [];
});
watch(() => draft.value.field, () => { draft.value.hiddenCategories = []; });

const rampPreview = (colors, invert = false) => `linear-gradient(90deg, ${rampColors(colors, 9, invert).join(', ')})`;
const palettePreview = colors => `linear-gradient(90deg, ${colors.slice(0, 8).flatMap((c, i, a) => [`${c} ${(i / a.length) * 100}%`, `${c} ${((i + 1) / a.length) * 100}%`]).join(', ')})`;

function toggleList(list, value) {
  const i = list.indexOf(value);
  if (i >= 0) list.splice(i, 1); else list.push(value);
}
const allCategoriesShown = computed(() => !draft.value.hiddenCategories.length);
function setAllCategories(show) {
  draft.value.hiddenCategories = show ? [] : (model.value.categories || []).map(c => c.value);
}

/* Histograma: barras grises y una línea por cada corte de clase, del color de la clase */
const histo = computed(() => {
  const h = model.value.histogram;
  if (!h || !h.counts.length) return null;
  const top = Math.max(...h.counts) || 1;
  const span = h.max - h.min || 1;
  const w = 100 / h.counts.length;
  return {
    bars: h.counts.map((c, i) => ({ x: i * w, w: Math.max(0.1, w - 0.6), h: (c / top) * 100 })),
    cuts: model.value.breaks.slice(1, -1).map((b, i) => ({ x: ((b - h.min) / span) * 100, color: model.value.colors[i + 1] })),
    min: fmtNumber(h.min, draft.value.precision), max: fmtNumber(h.max, draft.value.precision)
  };
});

async function apply() {
  saving.value = true;
  await saveLayerStyle(props.entry.id, draft.value);
  draft.value = styleConfigOf(props.entry);
  saving.value = false;
}
function reset() { draft.value = styleConfigOf(props.entry); }
function closeOnEsc(ev, which) { if (ev.key === 'Escape') which.value = false; }
</script>

<template>
  <div class="symb">
    <h3 class="prop-title">Simbología</h3>
    <p class="prop-desc">Cambia cómo se dibuja la capa, como en QGIS. El archivo y sus atributos no se modifican.</p>

    <!-- Tipo de representación -->
    <div class="symb-modes" role="radiogroup" aria-label="Tipo de representación">
      <button v-for="[k, label, icon] in MODES" :key="k" type="button" role="radio" :aria-checked="String(draft.mode === k)"
        :disabled="k !== 'single' && (!loaded || (k === 'graduated' ? !numericFields.length : !allFields.length))"
        @click="draft.mode = k"><Icon :name="icon" />{{ label }}</button>
    </div>
    <p v-if="!loaded" class="hint">Activa la capa para clasificarla por sus atributos.</p>

    <!-- Categorizado y Graduado: valor -->
    <template v-if="draft.mode !== 'single'">
      <div class="field">
        <label for="symbField">Valor</label>
        <select id="symbField" v-model="draft.field" class="select">
          <option v-for="f in (draft.mode === 'graduated' ? numericFields : allFields)" :key="f" :value="f">{{ f }}</option>
        </select>
      </div>
    </template>

    <!-- Graduado -->
    <template v-if="draft.mode === 'graduated'">
      <div class="field">
        <span class="label" id="symbRampLabel">Rampa de color</span>
        <div class="symb-pick" @keydown="closeOnEsc($event, rampOpen)">
          <button type="button" class="symb-pick-btn" aria-labelledby="symbRampLabel" aria-haspopup="listbox" :aria-expanded="String(rampOpen)" @click="rampOpen = !rampOpen">
            <span class="symb-bar" :style="{ background: rampPreview(RAMPS[draft.ramp].colors, draft.invert) }"></span>
            <span class="symb-pick-name">{{ RAMPS[draft.ramp].label }}</span>
            <Icon name="chevron-down" />
          </button>
          <ul v-if="rampOpen" class="symb-pick-list" role="listbox" aria-labelledby="symbRampLabel">
            <li v-for="(r, k) in RAMPS" :key="k">
              <button type="button" role="option" :aria-selected="String(draft.ramp === k)" @click="draft.ramp = k; rampOpen = false">
                <span class="symb-bar" :style="{ background: rampPreview(r.colors, draft.invert) }"></span><span>{{ r.label }}</span>
              </button>
            </li>
          </ul>
        </div>
        <label class="symb-check"><input v-model="draft.invert" type="checkbox"> Invertir rampa</label>
      </div>

      <div class="field">
        <label for="symbMethod">Modo de clasificación</label>
        <select id="symbMethod" v-model="draft.classification" class="select">
          <option v-for="(label, k) in METHODS" :key="k" :value="k">{{ label }}</option>
        </select>
      </div>
      <div class="grid2">
        <div class="field">
          <label for="symbClasses">Clases</label>
          <select id="symbClasses" v-model.number="draft.classes" class="select">
            <option v-for="n in 8" :key="n" :value="n + 1">{{ n + 1 }}</option>
          </select>
        </div>
        <div class="field">
          <label for="symbPrecision">Precisión</label>
          <select id="symbPrecision" v-model.number="draft.precision" class="select">
            <option v-for="n in 5" :key="n" :value="n - 1">{{ n === 1 ? 'Sin decimales' : `${n - 1} decimales` }}</option>
          </select>
        </div>
      </div>

      <figure v-if="histo" class="symb-histo" aria-label="Histograma de los valores con los cortes de clase">
        <svg viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden="true">
          <rect v-for="(b, i) in histo.bars" :key="i" :x="b.x" :y="40 - b.h * 0.4" :width="b.w" :height="b.h * 0.4" class="symb-histo-bar" />
          <line v-for="(c, i) in histo.cuts" :key="'c' + i" :x1="c.x" :x2="c.x" y1="0" y2="40" :stroke="c.color" class="symb-histo-cut" />
        </svg>
        <figcaption><span>{{ histo.min }}</span><span>Histograma · {{ model.values.length.toLocaleString('es-MX') }} valores</span><span>{{ histo.max }}</span></figcaption>
      </figure>

      <table v-if="model.mode === 'graduated' && model.labels.length" class="symb-table">
        <thead><tr><th scope="col"><span class="sr-only">Visible</span></th><th scope="col">Símbolo</th><th scope="col">Valores</th><th scope="col" class="num">Recuento</th></tr></thead>
        <tbody>
          <tr v-for="(label, i) in model.labels" :key="i" :class="{ 'is-off': draft.hiddenClasses.includes(i) }">
            <td><input type="checkbox" :checked="!draft.hiddenClasses.includes(i)" :aria-label="`Mostrar la clase ${label}`" @change="toggleList(draft.hiddenClasses, i)"></td>
            <td><span class="symb-swatch" :style="{ background: model.colors[i], borderColor: draft.color }"></span></td>
            <td>{{ label }}</td>
            <td class="num">{{ model.counts[i].toLocaleString('es-MX') }}</td>
          </tr>
        </tbody>
      </table>
      <p v-if="model.sinValor" class="hint">{{ model.sinValor.toLocaleString('es-MX') }} entidades sin valor numérico se dibujan solo con el contorno.</p>
    </template>

    <!-- Categorizado -->
    <template v-if="draft.mode === 'categorized'">
      <div class="field">
        <span class="label" id="symbPaletteLabel">Colores</span>
        <div class="symb-pick" @keydown="closeOnEsc($event, paletteOpen)">
          <button type="button" class="symb-pick-btn" aria-labelledby="symbPaletteLabel" aria-haspopup="listbox" :aria-expanded="String(paletteOpen)" @click="paletteOpen = !paletteOpen">
            <span class="symb-bar" :style="{ background: palettePreview(PALETTES[draft.palette].colors) }"></span>
            <span class="symb-pick-name">{{ PALETTES[draft.palette].label }}</span>
            <Icon name="chevron-down" />
          </button>
          <ul v-if="paletteOpen" class="symb-pick-list" role="listbox" aria-labelledby="symbPaletteLabel">
            <li v-for="(p, k) in PALETTES" :key="k">
              <button type="button" role="option" :aria-selected="String(draft.palette === k)" @click="draft.palette = k; paletteOpen = false">
                <span class="symb-bar" :style="{ background: palettePreview(p.colors) }"></span><span>{{ p.label }}</span>
              </button>
            </li>
          </ul>
        </div>
      </div>

      <div v-if="model.mode === 'categorized'" class="symb-table-head">
        <span>{{ model.categories.length }} categorías</span>
        <button type="button" class="btn btn-quiet btn-sm" @click="setAllCategories(!allCategoriesShown)">{{ allCategoriesShown ? 'Ocultar todas' : 'Mostrar todas' }}</button>
      </div>
      <table v-if="model.mode === 'categorized'" class="symb-table">
        <thead><tr><th scope="col"><span class="sr-only">Visible</span></th><th scope="col">Símbolo</th><th scope="col">Valor</th><th scope="col" class="num">Recuento</th></tr></thead>
        <tbody>
          <tr v-for="c in model.categories" :key="c.value" :class="{ 'is-off': draft.hiddenCategories.includes(c.value) }">
            <td><input type="checkbox" :checked="!draft.hiddenCategories.includes(c.value)" :aria-label="`Mostrar ${c.value}`" @change="toggleList(draft.hiddenCategories, c.value)"></td>
            <td><span class="symb-swatch" :style="{ background: c.color, borderColor: draft.color }"></span></td>
            <td>{{ c.value }}</td>
            <td class="num">{{ c.count.toLocaleString('es-MX') }}</td>
          </tr>
        </tbody>
      </table>
      <p v-if="model.omitidas" class="hint">Se muestran las primeras {{ MAX_CATEGORIES }} categorías; las {{ model.omitidas.toLocaleString('es-MX') }} restantes se dibujan solo con el contorno. Para campos con muchos valores distintos conviene Graduado.</p>
    </template>

    <!-- Símbolo: común a los tres modos -->
    <div class="section-label">Símbolo</div>
    <div class="grid2">
      <div v-if="draft.mode === 'single'" class="field"><label for="symbFill">Relleno</label><input id="symbFill" v-model="draft.fillColor" class="input" type="color"></div>
      <div class="field"><label for="symbStroke">Contorno</label><input id="symbStroke" v-model="draft.color" class="input" type="color"></div>
    </div>
    <div class="field"><label for="symbFillOpacity">Opacidad del relleno <output>{{ Math.round(draft.fillOpacity * 100) }} %</output></label><input id="symbFillOpacity" v-model.number="draft.fillOpacity" type="range" min="0" max="1" step="0.05"></div>
    <div class="grid2">
      <div class="field"><label for="symbWeight">Grosor <output>{{ draft.weight }} px</output></label><input id="symbWeight" v-model.number="draft.weight" type="range" min="0" max="8" step="0.5"></div>
      <div class="field"><label for="symbOpacity">Opacidad del contorno <output>{{ Math.round(draft.opacity * 100) }} %</output></label><input id="symbOpacity" v-model.number="draft.opacity" type="range" min="0" max="1" step="0.05"></div>
    </div>
    <div class="field"><label for="symbRadius">Tamaño de puntos <output>{{ draft.pointRadius }} px</output></label><input id="symbRadius" v-model.number="draft.pointRadius" type="range" min="2" max="20" step="1"></div>

    <div class="prop-actions symb-actions">
      <button type="button" class="btn btn-quiet btn-sm" :disabled="!dirty || saving" @click="reset"><Icon name="rotate-ccw" />Descartar cambios</button>
      <button type="button" class="btn btn-primary btn-sm" :disabled="saving" @click="apply"><Icon name="check" />{{ saving ? 'Guardando…' : 'Aplicar' }}</button>
    </div>
    <p class="hint">Las capas locales se guardan en este navegador. Las publicadas también se envían al servidor cuando la API de estilos está disponible.</p>
  </div>
</template>
