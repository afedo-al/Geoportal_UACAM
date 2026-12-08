<script setup>
/* Inicio: la puerta de entrada de DeltaMap-CEDESU, con la estructura de los portales de la UACAM (uacam.mx y
   cedesu.uacam.mx): franja azul con título y línea dorada, accesos rápidos en tarjetas que montan sobre ella,
   secciones con título azul y un pie institucional. Debajo, un mapa vivo y los estudios disponibles. */
import { ref, computed, onMounted, onBeforeUnmount } from 'vue';
import { useRouter } from 'vue-router';
import OLMap from 'ol/Map.js';
import View from 'ol/View.js';
import VectorLayer from 'ol/layer/Vector.js';
import VectorSource from 'ol/source/Vector.js';
import Feature from 'ol/Feature.js';
import Point from 'ol/geom/Point.js';
import Zoom from 'ol/control/Zoom.js';
import Attribution from 'ol/control/Attribution.js';
import { defaults as defaultInteractions } from 'ol/interaction/defaults.js';
import { Style, Fill, Stroke, Circle as CircleStyle } from 'ol/style.js';
import { fromLonLat } from 'ol/proj.js';
import Icon from '../components/Icon.vue';
import { PLACES } from '../lib/datasets.js';
import { studyList, showLayerInfo } from '../stores/layers.js';
import { session } from '../stores/session.js';
import { fmtDate } from '../lib/format.js';
import { addBaseTo } from '../stores/map.js';
import { BRAND, alpha } from '../lib/brand.js';

const router = useRouter();
const logoUacam = `${import.meta.env.BASE_URL}img/uacam.webp`;
const logoCedesu = `${import.meta.env.BASE_URL}img/cedesu.webp`;

function go(path) { router.push(path); }
function focusSearch() { document.querySelector('input[type=search]')?.focus(); }

/* Accesos: todos ven el mapa y el catálogo; con sesión se suman los de trabajo */
const accesos = computed(() => {
  const list = [
    { icon: 'map', titulo: 'Explorar el mapa', texto: 'Activa capas, consulta sus datos y mide distancias y áreas.', run: () => go('/') },
    { icon: 'book-open', titulo: 'Catálogo de estudios', texto: 'Busca por tema o año y abre la ficha de cada estudio.', run: () => go('/catalogo') },
    { icon: 'search', titulo: 'Buscar un lugar o coordenada', texto: 'Escribe un municipio, una localidad o unas coordenadas.', run: focusSearch }
  ];
  if (session.admin) {
    list.push(
      { icon: 'upload', titulo: 'Cargar datos', texto: 'Sube archivos, revisa su vista previa y envíalos a revisión.', run: () => go('/carga'), admin: true },
      { icon: 'satellite-dish', titulo: 'Captura GPS', texto: 'Registra puntos de campo o importa un Excel.', run: () => go('/gps'), admin: true },
      { icon: 'shield-check', titulo: 'Revisión', texto: 'Aprueba, devuelve o publica las capas enviadas.', run: () => go('/revision'), admin: true }
    );
  }
  return list;
});

/* Estudios del catálogo (los publicados primero) */
const estudios = computed(() => studyList().slice(0, 6));
const totalEstudios = computed(() => studyList().length);
/* Sello de fecha de cada estudio: año arriba, mes abreviado abajo (la fecha puede traer solo el año o el mes) */
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const anio = d => String(d).slice(0, 4);
const mes = d => MESES[Number(String(d).slice(5, 7)) - 1] || '';

/* ---------------- mapa vivo ---------------- */
const mapEl = ref(null);
const current = ref(0);
const playing = ref(false);
const place = computed(() => PLACES[current.value]);
const coordText = computed(() => `${place.value[2].toFixed(2)}° N · ${Math.abs(place.value[3]).toFixed(2)}° O`);

let map = null;
let markers = null;
let timer = null;
const reduced = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

const dot = new Style({ image: new CircleStyle({ radius: 5, fill: new Fill({ color: BRAND.white }), stroke: new Stroke({ color: BRAND.navy, width: 2 }) }) });
const halo = new Style({ image: new CircleStyle({ radius: 16, fill: new Fill({ color: alpha(BRAND.gold, 0.35) }) }) });
const active = new Style({ image: new CircleStyle({ radius: 8, fill: new Fill({ color: BRAND.gold }), stroke: new Stroke({ color: BRAND.navy, width: 2 }) }) });

function fly(i, animate = true) {
  current.value = i;
  markers?.changed();
  const view = map?.getView();
  if (!view) return;
  const center = fromLonLat([PLACES[i][3], PLACES[i][2]]);
  if (animate && !reduced) view.animate({ center, zoom: 9.2, duration: 1800 });
  else { view.setCenter(center); view.setZoom(9.2); }
}
function next() { fly((current.value + 1) % PLACES.length); }
function play() { stop(); playing.value = true; timer = setInterval(() => { if (!document.hidden) next(); }, 7000); }
function stop() { playing.value = false; clearInterval(timer); timer = null; }
function togglePlay() { playing.value ? stop() : play(); }
function pick(i) { stop(); fly(i); }

onMounted(() => {
  const src = new VectorSource({
    features: PLACES.map(([name, , lat, lon], i) => {
      const f = new Feature({ geometry: new Point(fromLonLat([lon, lat])), name });
      f.set('i', i);
      return f;
    })
  });
  markers = new VectorLayer({ source: src, style: f => (f.get('i') === current.value ? [halo, active] : dot) });
  map = new OLMap({
    target: mapEl.value,
    controls: [
      new Zoom({ zoomInTipLabel: 'Acercar', zoomOutTipLabel: 'Alejar' }),
      new Attribution({ collapsible: true, collapsed: true, tipLabel: 'Atribuciones' })
    ],
    interactions: defaultInteractions({ mouseWheelZoom: false }),   // la rueda sigue desplazando la página
    layers: [markers],
    view: new View({ center: fromLonLat([-90.5, 19.2]), zoom: 6.8 })
  });
  addBaseTo(map, 'limpio');
  /* Al tocar un punto, el mapa va a ese lugar; si la persona mueve el mapa, el recorrido se detiene */
  map.on('singleclick', e => {
    const f = map.forEachFeatureAtPixel(e.pixel, ft => ft, { layerFilter: l => l === markers });
    if (f) pick(f.get('i'));
  });
  map.on('pointermove', e => { mapEl.value.style.cursor = map.hasFeatureAtPixel(e.pixel, { layerFilter: l => l === markers }) ? 'pointer' : ''; });
  map.on('movestart', e => { if (e.map.getView().getInteracting()) stop(); });
  fly(0, false);
  setTimeout(() => { if (map) fly(0); }, 400);
  if (!reduced) play();
});

onBeforeUnmount(() => { stop(); map?.setTarget(null); map = null; });
</script>

<template>
  <section class="inicio">
    <!-- Franja principal, como la portada de uacam.mx -->
    <header class="hero">
      <div class="hero-in">
        <div class="hero-texto">
          <p class="hero-sello">Universidad Autónoma de Campeche · CEDESU</p>
          <h1>DeltaMap-CEDESU</h1>
          <span class="linea-oro" aria-hidden="true"></span>
          <p class="hero-lema">
            La información geográfica de los estudios del Centro de Estudios para el Desarrollo Sustentable y
            Aprovechamiento de la Vida Silvestre, en un solo lugar.
          </p>
          <div class="hero-acciones">
            <button type="button" class="btn btn-gold btn-lg" @click="go('/')"><Icon name="map" />Explorar el mapa</button>
            <button type="button" class="btn btn-claro btn-lg" @click="go('/catalogo')"><Icon name="book-open" />Catálogo de estudios</button>
          </div>
        </div>
        <div class="hero-escudos" aria-hidden="true">
          <img :src="logoUacam" alt="" />
          <img :src="logoCedesu" alt="" />
        </div>
      </div>
    </header>

    <div class="inicio-pagina">
      <!-- Accesos rápidos: tarjetas blancas que montan sobre la franja -->
      <nav class="accesos" :aria-label="session.admin ? 'Qué quieres hacer' : 'Accesos rápidos'">
        <button v-for="a in accesos" :key="a.titulo" type="button" class="acceso" :data-admin="String(!!a.admin)" @click="a.run">
          <span class="acceso-icono"><Icon :name="a.icon" /></span>
          <span class="acceso-texto"><b>{{ a.titulo }}</b><span>{{ a.texto }}</span></span>
          <Icon name="chevron-right" class="ic-14 acceso-flecha" />
        </button>
      </nav>

      <div class="inicio-rejilla">
        <!-- Mapa -->
        <section class="seccion" aria-labelledby="inicioMapaTitulo">
          <div class="seccion-cab">
            <div>
              <h2 id="inicioMapaTitulo">Campeche en el mapa</h2>
              <p>Toca un punto o elige una cabecera municipal.</p>
            </div>
            <button type="button" class="btn btn-quiet btn-sm" :aria-label="playing ? 'Pausar el recorrido' : 'Reanudar el recorrido'" @click="togglePlay">
              <svg v-if="playing" viewBox="0 0 24 24" class="ic ic-play" aria-hidden="true"><rect x="6" y="5" width="4" height="14" rx="1" /><rect x="14" y="5" width="4" height="14" rx="1" /></svg>
              <svg v-else viewBox="0 0 24 24" class="ic ic-play" aria-hidden="true"><path d="M7 5v14l12-7z" /></svg>
              {{ playing ? 'Pausar' : 'Recorrer' }}
            </button>
          </div>
          <div class="caja caja-mapa">
            <div class="mapa-marco">
              <div ref="mapEl" class="mapa-ol" role="img" :aria-label="`Mapa de Campeche centrado en ${place[0]}`"></div>
              <div class="mapa-pie" aria-live="polite">
                <b>{{ place[0] }}</b>
                <span>Municipio de {{ place[1] }}</span>
                <code>{{ coordText }}</code>
              </div>
            </div>
            <div class="chips" role="group" aria-label="Cabeceras municipales">
              <button v-for="(p, i) in PLACES" :key="p[0]" type="button" class="chip" :aria-pressed="String(i === current)" @click="pick(i)">{{ p[0] }}</button>
            </div>
          </div>
        </section>

        <!-- Estudios -->
        <section class="seccion" aria-labelledby="inicioEstudiosTitulo">
          <div class="seccion-cab">
            <div>
              <h2 id="inicioEstudiosTitulo">Estudios disponibles</h2>
              <p>{{ totalEstudios }} en el catálogo</p>
            </div>
            <button type="button" class="btn btn-quiet btn-sm" @click="go('/catalogo')">Ver todos<Icon name="chevron-right" class="ic-14" /></button>
          </div>
          <ul v-if="estudios.length" class="estudios">
            <li v-for="e in estudios" :key="e.id">
              <button type="button" class="estudio" :aria-label="`Ficha de ${e.title}`" @click="showLayerInfo(e.id)">
                <span class="estudio-fecha" aria-hidden="true">
                  <template v-if="e.date"><b>{{ anio(e.date) }}</b><span>{{ mes(e.date) }}</span></template>
                  <Icon v-else name="layers" />
                </span>
                <span class="estudio-cuerpo">
                  <span class="estudio-titulo">{{ e.title }}</span>
                  <span class="estudio-meta">
                    <span class="badge" :class="e.published ? 'badge-ok' : ''">{{ e.published ? 'Publicada' : 'Referencia' }}</span>
                    {{ e.theme }}<template v-if="e.date"> · {{ fmtDate(e.date) }}</template>
                  </span>
                </span>
              </button>
            </li>
          </ul>
          <p v-else class="caja vacio">Todavía no hay estudios en el catálogo.</p>
        </section>
      </div>
    </div>

    <!-- Pie institucional -->
    <footer class="pie">
      <div class="pie-in">
        <div class="pie-escudos">
          <img :src="logoUacam" alt="Universidad Autónoma de Campeche" />
          <img :src="logoCedesu" alt="Centro de Estudios para el Desarrollo Sustentable y Aprovechamiento de la Vida Silvestre (CEDESU)" />
        </div>
        <p>
          <b>Universidad Autónoma de Campeche</b>
          Desarrollado por la Facultad de Ingeniería en colaboración con el Centro de Estudios para el Desarrollo
          Sustentable y Aprovechamiento de la Vida Silvestre (CEDESU).
        </p>
      </div>
    </footer>
  </section>
</template>

<style scoped>
.inicio { height: 100%; min-height: 0; overflow-y: auto; background: var(--ground); color: var(--text); display: flex; flex-direction: column; }

/* ---------- franja principal ---------- */
.hero {
  position: relative; overflow: hidden; color: #fff; flex: none;   /* sin esto, la columna flexible la encoge */
  background:
    radial-gradient(1200px 420px at 85% -10%, rgb(255 196 0 / 12%), transparent 60%),
    linear-gradient(135deg, var(--navy-900) 0%, var(--navy-800) 62%, var(--navy-700) 100%);
}
.hero::after {   /* retícula tenue de coordenadas, guiño cartográfico */
  content: ""; position: absolute; inset: 0; pointer-events: none; opacity: 0.07;
  background-image: linear-gradient(#fff 1px, transparent 1px), linear-gradient(90deg, #fff 1px, transparent 1px);
  background-size: 56px 56px;
  mask-image: linear-gradient(90deg, transparent 30%, #000 100%);
}
.hero-in { position: relative; z-index: 1; max-width: 1240px; margin: 0 auto; padding: 48px var(--s-6) 96px; display: flex; align-items: center; gap: var(--s-6); }
.hero-texto { flex: 1; min-width: 0; }
.hero-sello { margin: 0 0 var(--s-3); font-size: var(--fs-12); font-weight: 700; letter-spacing: 0.12em; text-transform: uppercase; color: var(--gold-500); }
.hero h1 { margin: 0; font-size: clamp(32px, 4.4vw, 52px); font-weight: 900; letter-spacing: -0.02em; line-height: 1.05; color: #fff; }
.linea-oro { display: block; width: 72px; height: 5px; margin: var(--s-4) 0; border-radius: 3px; background: var(--gold-500); }
.hero-lema { margin: 0; max-width: 62ch; font-size: var(--fs-16); line-height: 1.6; color: rgb(255 255 255 / 86%); }
.hero-acciones { display: flex; flex-wrap: wrap; gap: var(--s-3); margin-top: var(--s-6); }
.btn-lg { height: 46px; padding: 0 20px; border-radius: 7px; font-size: var(--fs-15); }
.btn-claro { background: rgb(255 255 255 / 10%); color: #fff; box-shadow: inset 0 0 0 1px rgb(255 255 255 / 45%); }
@media (hover: hover) { .btn-claro:hover { background: rgb(255 255 255 / 18%); } }
.hero-escudos { flex: none; display: flex; gap: var(--s-4); }
.hero-escudos img { width: 112px; height: 112px; object-fit: contain; padding: 12px; border-radius: 18px; background: #fff; box-shadow: 0 10px 30px rgb(0 0 0 / 28%); }

/* ---------- cuerpo ---------- */
.inicio-pagina { position: relative; z-index: 2; width: 100%; max-width: 1240px; margin: -64px auto 0; padding: 0 var(--s-6) 56px; flex: 1 0 auto; }

.accesos { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: var(--s-3); }
.acceso {
  display: flex; align-items: center; gap: var(--s-3); width: 100%; min-height: 96px; padding: var(--s-4);
  border: 1px solid var(--line); border-bottom: 3px solid var(--navy-900); border-radius: 10px; background: var(--surface);
  box-shadow: 0 10px 28px rgb(0 31 70 / 10%); font: inherit; color: inherit; text-align: left; cursor: pointer;
  transition: transform var(--d-fast) var(--ease-out), border-color var(--d-fast) ease, box-shadow var(--d-fast) ease;
}
@media (hover: hover) { .acceso:hover { transform: translateY(-2px); border-bottom-color: var(--gold-500); box-shadow: 0 14px 32px rgb(0 31 70 / 16%); } }
.acceso-icono { flex: none; width: 44px; height: 44px; display: grid; place-items: center; border-radius: 50%; background: var(--navy-900); color: var(--gold-500); }
.acceso[data-admin="true"] .acceso-icono { background: var(--gold-500); color: var(--navy-900); }
.acceso-texto { flex: 1; min-width: 0; display: grid; gap: 2px; }
.acceso-texto b { font-size: var(--fs-15); font-weight: 700; color: var(--navy-900); }
.acceso-texto span { font-size: var(--fs-12); color: var(--text-3); line-height: 1.45; }
.acceso-flecha { color: var(--text-3); }

.inicio-rejilla { display: grid; grid-template-columns: minmax(0, 1.45fr) minmax(0, 1fr); gap: var(--s-6); margin-top: 40px; align-items: start; }
.seccion { min-width: 0; }
.seccion-cab { display: flex; align-items: flex-end; justify-content: space-between; gap: var(--s-3); margin-bottom: var(--s-4); }
.seccion-cab h2 { margin: 0; font-size: var(--fs-22); font-weight: 800; color: var(--navy-900); letter-spacing: -0.01em; }
.seccion-cab h2::after { content: ""; display: block; width: 48px; height: 4px; margin-top: 8px; border-radius: 2px; background: var(--gold-500); }
.seccion-cab p { margin: 8px 0 0; font-size: var(--fs-13); color: var(--text-3); }

.caja { border: 1px solid var(--line); border-radius: 10px; background: var(--surface); min-width: 0; box-shadow: 0 1px 2px rgb(0 31 70 / 5%); }

/* mapa */
.caja-mapa { padding: var(--s-3); }
.mapa-marco { position: relative; height: 400px; border-radius: 8px; overflow: hidden; background: var(--surface-3); }
.mapa-ol { position: absolute; inset: 0; }
/* El logo de MapTiler va abajo a la derecha, junto a las atribuciones: la tarjeta del lugar ocupa la izquierda */
.mapa-ol :deep(.maptiler-logo) { left: auto; right: 40px; bottom: 9px; }
.mapa-pie { position: absolute; left: 10px; bottom: 10px; display: grid; gap: 1px; padding: 6px 12px; border-left: 4px solid var(--gold-500); border-radius: 6px; background: rgb(255 255 255 / 94%); box-shadow: 0 1px 6px rgb(0 31 70 / 18%); pointer-events: none; }
.mapa-pie b { font-size: var(--fs-14); color: var(--navy-900); }
.mapa-pie span { font-size: var(--fs-12); color: var(--text-2); }
.mapa-pie code { font-family: var(--mono); font-size: var(--fs-11); color: var(--text-3); }
.chips { display: flex; flex-wrap: wrap; gap: 6px; padding: var(--s-3) 2px 2px; }
.chip { padding: 4px 11px; border: 1px solid var(--line-strong); border-radius: 999px; background: var(--surface); color: var(--text-2); font: inherit; font-size: var(--fs-12); cursor: pointer; }
.chip:hover { background: var(--surface-2); }
.chip[aria-pressed="true"] { background: var(--navy-900); border-color: var(--navy-900); color: #fff; font-weight: 600; }
.ic-play { width: 14px; height: 14px; fill: currentColor; stroke: none; }

/* estudios: tarjetas con sello de fecha azul, como los avisos de uacam.mx */
.estudios { list-style: none; margin: 0; padding: 0; display: grid; gap: var(--s-2); }
.estudio { display: flex; align-items: center; gap: var(--s-3); width: 100%; padding: var(--s-3); border: 1px solid var(--line); border-radius: 10px; background: var(--surface); font: inherit; color: inherit; text-align: left; cursor: pointer; transition: border-color var(--d-fast) ease, box-shadow var(--d-fast) ease; }
@media (hover: hover) { .estudio:hover { border-color: var(--navy-100); box-shadow: 0 6px 18px rgb(0 31 70 / 9%); } }
.estudio-fecha { flex: none; width: 52px; height: 52px; display: grid; place-content: center; text-align: center; border-radius: 8px; background: var(--navy-900); color: #fff; line-height: 1.1; }
.estudio-fecha b { font-size: var(--fs-15); font-weight: 800; }
.estudio-fecha span { font-size: var(--fs-11); text-transform: uppercase; letter-spacing: 0.06em; color: var(--gold-500); font-weight: 700; }
.estudio-cuerpo { flex: 1; min-width: 0; display: grid; gap: 4px; }
.estudio-titulo { font-size: var(--fs-14); font-weight: 700; color: var(--navy-900); overflow-wrap: anywhere; }
.estudio-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: var(--fs-12); color: var(--text-3); }
.vacio { margin: 0; padding: var(--s-4); color: var(--text-3); font-size: var(--fs-13); }

/* ---------- pie institucional ---------- */
.pie { flex: none; background: var(--surface); border-top: 4px solid var(--navy-900); }
.pie-in { max-width: 1240px; margin: 0 auto; padding: var(--s-5) var(--s-6); display: flex; align-items: center; gap: var(--s-5); }
.pie-escudos { display: flex; gap: var(--s-3); flex: none; }
.pie-escudos img { width: 52px; height: 52px; object-fit: contain; }
.pie p { margin: 0; font-size: var(--fs-13); color: var(--text-3); line-height: 1.55; }
.pie p b { display: block; color: var(--navy-900); font-size: var(--fs-14); font-weight: 800; }

@media (max-width: 960px) {
  .inicio-rejilla { grid-template-columns: 1fr; }
  .mapa-marco { height: 320px; }
  .hero-escudos img { width: 84px; height: 84px; }
}
@media (max-width: 650px) {
  .hero-in { padding: 32px 16px 84px; }
  .hero-escudos { display: none; }
  .inicio-pagina { padding: 0 16px 48px; }
  .accesos { grid-template-columns: 1fr; }
  .acceso { min-height: 0; }
  .mapa-marco { height: 280px; }
  .pie-in { flex-direction: column; align-items: flex-start; padding: var(--s-4) 16px; }
}
@media (prefers-reduced-motion: reduce) { .acceso { transition: none; } .acceso:hover { transform: none; } }
</style>
