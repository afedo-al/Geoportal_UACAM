/* Conjuntos de datos de prueba (Shapefile de QGIS convertidos a GeoJSON en public/data/).
   Se reproyectaron a WGS 84 y se simplificaron (Douglas-Peucker) solo para visualización web. */
import { fmtNum } from './format.js';

export const GROUPS = [
  { id: 'publicadas', name: 'Capas publicadas' },
  { id: 'pruebas', name: 'Capas de referencia' },
  { id: 'sesion', name: 'Capas de la sesión' }
];

export const CONTACTO_CEDESU = {
  org: 'CEDESU · Universidad Autónoma de Campeche',
  nombre: 'Unidad de Información Geográfica',
  correo: 'geoportal@cedesu.uacam.mx (dato de ejemplo)',
  dir: 'San Francisco de Campeche, Campeche (dato de ejemplo)'
};

/* Cabeceras municipales de Campeche para la búsqueda de lugares (coordenadas aproximadas). */
export const PLACES = [
  ['San Francisco de Campeche', 'Campeche', 19.845, -90.523], ['Ciudad del Carmen', 'Carmen', 18.649, -91.822],
  ['Champotón', 'Champotón', 19.350, -90.722], ['Escárcega', 'Escárcega', 18.609, -90.739],
  ['Calkiní', 'Calkiní', 20.371, -90.051], ['Hecelchakán', 'Hecelchakán', 20.177, -90.133],
  ['Tenabo', 'Tenabo', 20.040, -90.224], ['Hopelchén', 'Hopelchén', 19.746, -89.845],
  ['Palizada', 'Palizada', 18.255, -92.092], ['Candelaria', 'Candelaria', 18.184, -91.044],
  ['Xpujil', 'Calakmul', 18.507, -89.394], ['Seybaplaya', 'Seybaplaya', 19.643, -90.690],
  ['Dzitbalché', 'Dzitbalché', 20.318, -90.054]
];

const DENS_BREAKS = [10, 25, 100, 500];
const DENS_COLORS = ['#e3eaf4', '#aec2de', '#6f93c5', '#1a5296', '#001f46'];
const densColor = d => DENS_COLORS[DENS_BREAKS.filter(b => d >= b).length];
/* Grupos climáticos: nombre, color y expresión sobre CLIMA_TIPO. La misma lista alimenta el estilo del mapa y la
   simbología «basada en reglas» que muestra el panel (se guarda como texto para poder editarla y persistirla). */
const CLIMA_GROUPS = [
  ['Cálido', '#2f8a4a', '^A'],
  ['Semicálido', '#9cbf4a', '^\\(A\\)C'],
  ['Templado', '#3d8c9a', "^C(?!b'|c)"],
  ['Semifrío y frío', '#7383c2', "^(Cb'|Cc|E)"],
  ['Árido y semiárido', '#d6b36a', '^BS'],
  ['Muy árido', '#c6763f', '^BW']
].map(([nombre, color, patron]) => [nombre, color, patron, new RegExp(patron)]);
const climaGroup = t => CLIMA_GROUPS.find(g => g[3].test(String(t || ''))) || ['Sin clasificar', '#9aa3ad'];
/* Categorías de manejo de las ANP federales (campo CAT_MANEJO): clave, nombre y color */
const ANP_CATS = [
  ['RB', 'Reserva de la Biosfera', '#1f6b3a'],
  ['PN', 'Parque Nacional', '#4f9d4a'],
  ['APFF', 'Área de Protección de Flora y Fauna', '#a3c45a'],
  ['APRN', 'Área de Protección de Recursos Naturales', '#c9a64a'],
  ['MN', 'Monumento Natural', '#8a5a9e'],
  ['SANT', 'Santuario', '#2f8fa6']
];
const anpCat = c => ANP_CATS.find(x => x[0] === c) || ['', 'Sin categoría', '#9aa3ad'];
/* Cuencas hidrológicas de Quintana Roo (campo CUENCA): nombre y color */
const CUENCAS = [
  ['QUINTANA ROO', '#4a90c2'],
  ['YUCATAN', '#9cc3e0'],
  ['BAHÍA DE CHETUMAL Y OTRAS', '#2b5f8a'],
  ['CUENCAS CERRADAS', '#7fb8a8']
];
const cuencaColor = c => (CUENCAS.find(x => x[0] === c) || [null, '#9aa3ad'])[1];
const DENS_LABELS = DENS_COLORS.map((c, i) => i === 0 ? `Menos de ${DENS_BREAKS[0]}` : i === DENS_BREAKS.length ? `${DENS_BREAKS[i - 1]} o más` : `${DENS_BREAKS[i - 1]} a ${DENS_BREAKS[i]}`);
const testMeta = o => ({ cat: 'Capa de referencia', estatus: 'Referencia', tipo: 'Vector · Polígonos', escala: '—', palabras: [], access: 'Público', ...o });
const DATA = `${import.meta.env.BASE_URL}data/`;

/* style(p) recibe los atributos de la entidad y devuelve el estilo; zIndex fija el orden de dibujo */
export const DATASETS = [
  {
    id: 'qgisMunicipios', name: 'Municipios de Quintana Roo (2015)', url: `${DATA}municipios_qroo_2015.geojson`, visible: false, zIndex: 404, label: 'MUNICIPIO',
    sym: { t: 'ramp', ramp: DENS_COLORS },
    style: p => ({ color: '#ffffff', weight: 1.2, opacity: 1, fillColor: densColor(+p.DEN || 0), fillOpacity: 0.78 }),
    tip: p => `${p.MUNICIPIO} · ${fmtNum(p['POBLACIÓN'])} hab · ${fmtNum(p.DEN, 1)} hab/km²`,
    legend: { title: 'Densidad de población, hab/km² (campo DEN)', items: DENS_COLORS.map((c, i) => [c, DENS_LABELS[i]]) },
    /* La misma simbología, en el formato del panel de simbología: Graduado con cortes manuales */
    symbology: {
      mode: 'graduated', field: 'DEN', classification: 'manual', breaks: [null, ...DENS_BREAKS, null], colors: DENS_COLORS,
      labels: DENS_LABELS, classes: DENS_COLORS.length, color: '#ffffff', weight: 1.2, opacity: 1, fillOpacity: 0.78
    },
    meta: testMeta({
      id: 'QROO-2015', temas: 'División municipal · Población',
      resumen: 'Límites de los 11 municipios de Quintana Roo con población, superficie y densidad.',
      pub: '', act: '', ambito: 'Estado de Quintana Roo, México', res: 'Simplificado a ~40 m para la web', crs: 'Original EPSG:32616 (WGS 84 / UTM 16N) · se muestra en WGS 84',
      bbox: [17.81, 21.61, -89.42, -86.71], formato: 'Shapefile → GeoJSON', tam: '951 KB (SHP original)', lic: 'Por documentar',
      resp: 'Por documentar', fuente: 'Por documentar (cartografía regional)',
      linaje: '11_municipios_2015_v1.shp reproyectado de UTM 16N a WGS 84 y simplificado (Douglas-Peucker 0.0004°): 59 269 → 13 481 vértices. 3 polígonos corregidos para que sean válidos (sin autointersecciones).'
    })
  },
  {
    id: 'qgisEntidades', name: 'Entidades federativas', url: `${DATA}mexico_entidades.geojson`, visible: false, zIndex: 406, label: 'NOM_ENT',
    /* Niveles de detalle, como en Climas: 31 500 vértices bajan a ~5 000 y ~9 700 cuando el mapa está alejado */
    lod: [
      { url: `${DATA}mexico_entidades_z5.geojson`, minResolution: 3000 },
      { url: `${DATA}mexico_entidades_z6.geojson`, minResolution: 1200 }
    ],
    sym: { t: 'poly', c: '#001f46', f: 'transparent' },
    style: () => ({ color: '#001f46', weight: 1.1, opacity: 0.8, fillColor: '#001f46', fillOpacity: 0 }),
    symbology: { mode: 'single', color: '#001f46', fillColor: '#001f46', weight: 1.1, opacity: 0.8, fillOpacity: 0 },
    tip: p => `${p.NOM_ENT} · ${fmtNum(p['áreakm2'])} km²`,
    meta: testMeta({
      id: 'MEX-ENT', temas: 'División estatal',
      resumen: 'Límites de las 32 entidades federativas con superficie y división territorial.',
      pub: '', act: '', ambito: 'República Mexicana', res: 'Simplificado a ~400 m para la web', crs: 'EPSG:4326 (WGS 84)',
      bbox: [14.53, 32.72, -118.37, -86.71], formato: 'Shapefile → GeoJSON', tam: '10.7 MB (SHP original)', lic: 'Por documentar',
      resp: 'Por documentar', fuente: 'Por documentar (cartografía nacional)',
      linaje: 'mexico.shp simplificado (Douglas-Peucker 0.004°): 686 147 → 31 524 vértices. Las islas pequeñas se conservan sin simplificar. 13 polígonos corregidos para que sean válidos. Para escalas pequeñas se dibujan dos versiones más simplificadas (0.025° y 0.01°).'
    })
  },
  {
    id: 'qgisClimas', name: 'Climas de México (Köppen-García)', url: `${DATA}climas_conabio_1m.geojson`, visible: false, zIndex: 402, label: 'CLIMA_TIPO',
    /* Niveles de detalle: 1 182 polígonos y 72 000 vértices pesan al ver todo el país. Alejado se dibujan versiones
       simplificadas a 0.025° (~2.6 km) y 0.01° (~1 km), menos que un píxel a esas resoluciones (m/px de Web Mercator). */
    lod: [
      { url: `${DATA}climas_conabio_1m_z5.geojson`, minResolution: 3000 },
      { url: `${DATA}climas_conabio_1m_z6.geojson`, minResolution: 1200 }
    ],
    sym: { t: 'ramp', ramp: CLIMA_GROUPS.map(g => g[1]) },
    style: p => ({ color: '#ffffff', weight: 0.4, opacity: 0.8, fillColor: climaGroup(p.CLIMA_TIPO)[1], fillOpacity: 0.62 }),
    tip: p => `${p.CLIMA_TIPO} · ${climaGroup(p.CLIMA_TIPO)[0]}`,
    legend: { title: 'Grupo climático, agrupado a partir del campo CLIMA_TIPO', items: CLIMA_GROUPS.map(g => [g[1], g[0]]) },
    /* Basada en reglas: cada grupo es una expresión sobre CLIMA_TIPO; lo que no coincide queda «Sin clasificar» */
    symbology: {
      mode: 'rules', field: 'CLIMA_TIPO', rules: CLIMA_GROUPS.map(([label, color, pattern]) => ({ label, color, pattern })),
      elseLabel: 'Sin clasificar', elseColor: '#9aa3ad', color: '#ffffff', weight: 0.4, opacity: 0.8, fillOpacity: 0.62
    },
    meta: testMeta({
      id: 'REF-CONABIO-CLIMAS', temas: 'Clima · Clasificación de Köppen modificada por García',
      resumen: 'Tipos de clima de la República Mexicana según la clasificación de Köppen modificada por García, escala 1:1 000 000.',
      pub: '2001-05-11', act: '2001-05-11', ambito: 'República Mexicana', res: 'Escala 1:1 000 000 · simplificado a ~600 m para la web', crs: 'EPSG:4326 (WGS 84)',
      bbox: [14.54, 32.72, -118.4, -86.71], formato: 'Shapefile → GeoJSON', tam: '17.9 MB (SHP original)', lic: 'CC BY-NC 2.5 MX (citar a CONABIO)',
      escala: '1:1 000 000', resp: 'CONABIO', fuente: 'García, E. (1998). Climas, escala 1:1 000 000. CONABIO.',
      linaje: 'clima1mgw.shp simplificado (Douglas-Peucker 0.006°): 1 114 341 → 72 235 vértices, 1 182 polígonos. Textos del DBF recodificados. Para escalas pequeñas se dibujan dos versiones más simplificadas (0.025° y 0.01°).'
    })
  },
  {
    id: 'qgisAnp', name: 'Áreas naturales protegidas federales (2020)', url: `${DATA}anp_federales_2020.geojson`, visible: false, zIndex: 405, label: 'NOMBRE',
    /* Niveles de detalle, como en Climas: 28 200 vértices bajan a ~6 000 y ~8 600 cuando el mapa está alejado */
    lod: [
      { url: `${DATA}anp_federales_2020_z5.geojson`, minResolution: 3000 },
      { url: `${DATA}anp_federales_2020_z6.geojson`, minResolution: 1200 }
    ],
    sym: { t: 'ramp', ramp: ANP_CATS.map(c => c[2]) },
    style: p => ({ color: '#ffffff', weight: 0.8, opacity: 0.9, fillColor: anpCat(p.CAT_MANEJO)[2], fillOpacity: 0.55 }),
    tip: p => `${p.NOMBRE} · ${anpCat(p.CAT_MANEJO)[1]} · ${fmtNum(p.SUPERFICIE)} ha`,
    legend: { title: 'Categoría de manejo (campo CAT_MANEJO)', items: ANP_CATS.map(c => [c[2], c[1]]) },
    /* Basada en reglas: una regla por categoría de manejo, con su color */
    symbology: {
      mode: 'rules', field: 'CAT_MANEJO', rules: ANP_CATS.map(([clave, label, color]) => ({ label, color, pattern: `^${clave}$` })),
      elseLabel: 'Sin categoría', elseColor: '#9aa3ad', color: '#ffffff', weight: 0.8, opacity: 0.9, fillOpacity: 0.55
    },
    meta: testMeta({
      id: 'REF-CONANP-ANP-2020', temas: 'Conservación · Áreas naturales protegidas',
      resumen: 'Las 182 áreas naturales protegidas de competencia federal, con categoría de manejo, superficie terrestre y marina, y fechas de decreto.',
      pub: '2020-08', act: '2020-08', ambito: 'República Mexicana (áreas federales)', res: 'Simplificado a ~100 m para la web', crs: 'Original MEXICO ITRF 2008 (geográficas) · se muestra en WGS 84',
      bbox: [11.97, 32.48, -118.63, -85.4], formato: 'Shapefile → GeoJSON', tam: '7.1 MB (SHP original)',
      lic: 'Uso libre citando la fuente (CONANP)', resp: 'SEMARNAT · CONANP',
      fuente: 'CONANP (2020). Áreas Naturales Protegidas Federales de la República Mexicana, agosto 2020.',
      linaje: '182ANP_Geo_ITRF08_Agosto_2020.shp sin reproyectar (ITRF 2008 ≈ WGS 84) y simplificado (Douglas-Peucker 0.001°): 445 727 → 28 206 vértices. 1 polígono corregido para que sea válido. En CAT_DECRET se escribieron completas las abreviaturas (PN, PMN, RB, APFF, MN, SANT) y se corrigió «Faunica». Para escalas pequeñas se dibujan dos versiones más simplificadas (0.025° y 0.01°).'
    })
  },
  {
    id: 'qgisCuencas', name: 'Cuencas hidrológicas de Quintana Roo', url: `${DATA}cuencas_qroo.geojson`, visible: false, zIndex: 403, label: 'SUBCUENCA',
    sym: { t: 'ramp', ramp: CUENCAS.map(c => c[1]) },
    style: p => ({ color: '#ffffff', weight: 1, opacity: 0.9, fillColor: cuencaColor(p.CUENCA), fillOpacity: 0.6 }),
    tip: p => `${p.SUBCUENCA} · cuenca ${p.CUENCA} · ${fmtNum(p.AREA_KM2)} km²`,
    legend: { title: 'Cuenca (campo CUENCA)', items: CUENCAS.map(([n, c]) => [c, n]) },
    symbology: {
      mode: 'rules', field: 'CUENCA', rules: CUENCAS.map(([label, color]) => ({ label, color, pattern: `^${label}$` })),
      elseLabel: 'Otra cuenca', elseColor: '#9aa3ad', color: '#ffffff', weight: 1, opacity: 0.9, fillOpacity: 0.6
    },
    meta: testMeta({
      id: 'QROO-CUENCAS', temas: 'Hidrología · Cuencas y subcuencas',
      resumen: 'Subcuencas de las regiones hidrológicas 32 (Yucatán Norte) y 33 (Yucatán Este) que cubren Quintana Roo, con tipo de cuenca, drenaje y superficie.',
      pub: '', act: '', ambito: 'Estado de Quintana Roo, México', res: 'Simplificado a ~40 m para la web', crs: 'Original WGS 84 / UTM 16N (EPSG:32616) · se muestra en WGS 84',
      bbox: [17.82, 21.61, -89.42, -86.74], formato: 'Shapefile → GeoJSON', tam: '1.7 MB (SHP original)', lic: 'Por documentar',
      resp: 'Por documentar', fuente: 'Por documentar (subcuencas hidrológicas RH32 y RH33)',
      linaje: 'CuencasdeQRoo.shp reproyectado de UTM 16N a WGS 84 y simplificado (Douglas-Peucker 0.0004°): 106 230 → 17 517 vértices. 2 polígonos corregidos para que sean válidos. Se quitaron los campos internos layer y path.'
    })
  }
];
