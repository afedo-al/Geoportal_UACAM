<script setup>
import { ref, computed, watch, nextTick, onMounted } from 'vue';
import Icon from './Icon.vue';
import KeyValues from './KeyValues.vue';
import SymbologyPanel from './SymbologyPanel.vue';
import { ui, setDock } from '../stores/ui.js';
import { layers, entryById, showLayerInfo, zoomToLayer, exportMeta, copyCitation, symbologyModel } from '../stores/layers.js';
import { fmtDate } from '../lib/format.js';
import { moveInk, tabKeys, useSheet } from '../lib/ui-helpers.js';

const dock = ref(null);
const tabsEl = ref(null);
const entering = ref(null);
const sheet = useSheet('right', () => dock.value);
const TABS = [['info', 'Información'], ['style', 'Simbología'], ['attrs', 'Atributos'], ['meta', 'Metadatos']];

const e = computed(() => entryById(layers.selected));
const m = computed(() => e.value?.metaRecord);
const f = computed(() => layers.feature?.layer === layers.selected ? layers.feature : null);
/* Leyenda: la de la simbología aplicada (clases o categorías) o, si no hay, la que trae la capa */
const legend = computed(() => {
  const cfg = e.value?.styleConfig;
  if (cfg && cfg.mode !== 'single' && cfg.field && e.value.geojson) {
    const model = symbologyModel(e.value, cfg);
    /* Las clases y categorías desmarcadas no se dibujan, así que tampoco van en la leyenda */
    if (model.mode === 'graduated') return { title: cfg.field, items: model.labels.map((t, i) => [model.colors[i], t]).filter((_, i) => !cfg.hiddenClasses.includes(i)) };
    if (model.mode === 'categorized') return { title: cfg.field, items: model.categories.filter(c => !cfg.hiddenCategories.includes(c.value)).slice(0, 20).map(c => [c.color, c.value]) };
    if (model.mode === 'rules') return { title: cfg.field, items: model.rules.filter(r => r.count && !cfg.hiddenCategories.includes(r.label)).map(r => [r.color, r.label]) };
  }
  return e.value?.def?.legend || null;
});
const access = computed(() => m.value?.access || (m.value?.estatus === 'Completo' ? 'Pública' : 'Interna'));
const statusClass = computed(() => ['Completo', 'Publicada'].includes(m.value?.estatus) ? 'badge-ok' : 'badge-warn');

function setTab(t) { layers.tab = t; }
watch(() => layers.tab, t => {
  nextTick(() => moveInk(tabsEl.value));
  entering.value = null;
  requestAnimationFrame(() => { entering.value = t; });
});
watch(() => ui.docks.right, open => { if (open) nextTick(() => moveInk(tabsEl.value)); });
/* Con el panel cerrado no hay nada que medir: al abrirlo lo hace el watch de arriba */
const inkIfOpen = () => { if (ui.docks.right) moveInk(tabsEl.value); };
onMounted(() => { inkIfOpen(); document.fonts?.ready.then(inkIfOpen); });

function close() {
  setDock('right', false);
  nextTick(() => document.querySelector('[data-dock-open="right"]')?.focus({ preventScroll: true }));
}
</script>

<template>
  <section id="propsDock" ref="dock" class="dock dock-right" :inert="!ui.docks.right && !sheet.moving.value" aria-labelledby="propsTitle">
    <div class="dock-head" v-on="sheet.handlers">
      <span class="sheet-grip" aria-hidden="true"></span>
      <h2 id="propsTitle"><Icon name="info" />Propiedades</h2>
      <button type="button" class="icon-btn sheet-size" :aria-label="sheet.expanded.value ? 'Reducir el panel' : 'Expandir el panel'" :aria-expanded="String(sheet.expanded.value)" @click="sheet.toggleSize()">
        <Icon name="chevron-down" :class="{ 'is-up': !sheet.expanded.value }" />
      </button>
      <button type="button" class="icon-btn" data-tip="Ocultar propiedades" aria-label="Ocultar panel de propiedades" @click="close">
        <Icon name="panel-right" class="ic-desk" /><Icon name="x" class="ic-sheet" />
      </button>
    </div>
    <div ref="tabsEl" class="tabs" role="tablist" aria-label="Propiedades de la selección" @keydown="tabKeys($event, TABS.map(t => t[0]), layers.tab, setTab)">
      <button v-for="[k, label] in TABS" :key="k" type="button" role="tab" :data-tab="k" :id="`tab-${k}`" :aria-controls="`side-${k}`"
        :aria-selected="String(layers.tab === k)" :tabindex="layers.tab === k ? 0 : -1" @click="setTab(k)">{{ label }}</button>
      <span class="tab-ink" aria-hidden="true"></span>
    </div>
    <div class="dock-body">
      <template v-if="!e">
        <div v-for="[k] in TABS" v-show="layers.tab === k" :key="k" :id="`side-${k}`" class="tabpanel" role="tabpanel" :aria-labelledby="`tab-${k}`">
          <div class="empty flush"><strong>Nada seleccionado</strong><span>Elige una capa en el panel de capas o usa <Icon name="crosshair" class="ic-14" /> Identificar sobre el mapa.</span></div>
        </div>
      </template>
      <template v-else>
        <!-- Información -->
        <div v-show="layers.tab === 'info'" id="side-info" class="tabpanel" :class="{ 'is-entering': entering === 'info' }" role="tabpanel" aria-labelledby="tab-info">
          <h3 class="prop-title">{{ e.name }}</h3>
          <div class="prop-sub">
            <span v-if="e.kind === 'session'" class="badge badge-info">Sesión · no publicada</span>
            <span v-if="m" class="badge" :class="statusClass">{{ m.estatus }}</span>
          </div>
          <p class="prop-desc">{{ m?.resumen }}</p>
          <template v-if="legend">
            <div class="section-label">Simbología</div>
            <p class="prop-desc legend-title">{{ legend.title }}</p>
            <ul class="legend-list">
              <li v-for="[c, t] in legend.items" :key="t"><span class="swatch" :style="{ background: c }"></span>{{ t }}</li>
            </ul>
          </template>
          <p v-if="e.geojson" class="prop-desc count-note">{{ e.count.toLocaleString('es-MX') }} entidades cargadas.</p>
          <div class="section-label">Ficha</div>
          <KeyValues :rows="[['Responsable', m?.resp], ['Fuente', m?.fuente], ['Actualización', fmtDate(m?.act)], ['Escala', m?.escala], ['Formato', m?.formato], ['Sistema de referencia', m?.crs, true]]" />
          <div class="prop-actions">
            <button type="button" class="btn btn-secondary btn-sm" @click="showLayerInfo(e.id)"><Icon name="file-text" />Ficha completa</button>
            <button type="button" class="btn btn-quiet btn-sm" @click="zoomToLayer(e.id)"><Icon name="scan" />Acercar</button>
          </div>
        </div>

        <!-- Atributos -->
        <div v-show="layers.tab === 'style'" id="side-style" class="tabpanel" :class="{ 'is-entering': entering === 'style' }" role="tabpanel" aria-labelledby="tab-style">
          <SymbologyPanel v-if="e.olLayer" :key="e.id" :entry="e" />
          <div v-else class="empty flush"><strong>Sin simbología</strong><span>Esta ficha todavía no es una capa del mapa.</span></div>
        </div>

        <!-- Atributos -->
        <div v-show="layers.tab === 'attrs'" id="side-attrs" class="tabpanel" :class="{ 'is-entering': entering === 'attrs' }" role="tabpanel" aria-labelledby="tab-attrs">
          <template v-if="f">
            <h3 class="prop-title small">Entidad {{ f.index + 1 }} de {{ f.total }}</h3>
            <div class="prop-sub"><span class="badge">{{ f.geomType }}</span></div>
            <table class="attr-table spaced-top">
              <thead><tr><th>Campo</th><th>Valor</th></tr></thead>
              <tbody>
                <tr v-for="(v, k) in f.props" :key="k"><td><code>{{ k }}</code></td><td>{{ v }}</td></tr>
                <tr v-if="!Object.keys(f.props).length"><td colspan="2">La entidad no tiene atributos.</td></tr>
              </tbody>
            </table>
          </template>
          <template v-else>
            <p class="prop-desc flush-top">Usa Identificar y haz clic en una entidad para ver sus valores.</p>
            <table class="attr-table spaced-top">
              <thead><tr><th>Campo</th><th>Tipo</th><th>Descripción</th></tr></thead>
              <tbody>
                <tr v-for="a in m?.attrs || []" :key="a[0]"><td><code>{{ a[0] }}</code></td><td>{{ a[1] }}</td><td>{{ a[2] }}</td></tr>
                <tr v-if="!(m?.attrs || []).length"><td colspan="3">Los campos aparecen cuando la capa termina de cargarse.</td></tr>
              </tbody>
            </table>
          </template>
        </div>

        <!-- Metadatos -->
        <div v-show="layers.tab === 'meta'" id="side-meta" class="tabpanel" :class="{ 'is-entering': entering === 'meta' }" role="tabpanel" aria-labelledby="tab-meta">
          <template v-if="m">
            <div class="prop-sub flush-top"><span class="badge mono">{{ m.id }}</span><span class="badge" :class="statusClass">{{ m.estatus }}</span></div>
            <div class="section-label">Identificación</div>
            <KeyValues :rows="[['Tema', m.temas], ['Publicación', fmtDate(m.pub)], ['Licencia', m.lic], ['Acceso', access]]" />
            <div class="section-label">Cobertura</div>
            <KeyValues :rows="m.bbox ? [['Norte', `${m.bbox[1].toFixed(2)}°`, true], ['Sur', `${m.bbox[0].toFixed(2)}°`, true], ['Oeste', `${m.bbox[2].toFixed(2)}°`, true], ['Este', `${m.bbox[3].toFixed(2)}°`, true], ['Resolución', m.res]] : [['Extensión', 'Todavía no calculada'], ['Resolución', m.res]]" />
            <div class="section-label">Linaje</div>
            <p class="prop-desc flush-top">{{ m.linaje }}</p>
            <div class="prop-actions">
              <button type="button" class="btn btn-secondary btn-sm" @click="exportMeta(e.id)"><Icon name="code" />Exportar XML</button>
              <button type="button" class="btn btn-quiet btn-sm" @click="copyCitation(e.id)"><Icon name="quote" />Copiar cita</button>
            </div>
          </template>
        </div>
      </template>
    </div>
  </section>
</template>
