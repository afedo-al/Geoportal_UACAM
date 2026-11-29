import test from 'node:test';
import assert from 'node:assert/strict';
import {
  RAMPS, rampColors, numericValues, isNumericField, classBreaks, classOf, classLabels, classCounts, histogram,
  categories, EMPTY_CATEGORY, JENKS_SAMPLE, PALETTES, paletteColor, manualBreaks, ruleIndex, ruleCounts, compileRule
} from '../src/lib/classify.js';

const feats = values => values.map(v => ({ properties: { v } }));

test('intervalo igual divide el rango en partes iguales', () => {
  assert.deepEqual(classBreaks([0, 10, 20, 30, 40, 100], 4, 'equal'), [0, 25, 50, 75, 100]);
});

test('cuantiles dejan el mismo número de valores en cada clase', () => {
  const v = Array.from({ length: 100 }, (_, i) => i + 1);
  const b = classBreaks(v, 4, 'quantile');
  assert.equal(b.length, 5);
  assert.deepEqual(classCounts(v, b), [25, 25, 25, 25]);
});

test('cortes naturales (Jenks) separan grupos evidentes', () => {
  const v = [1, 2, 3, 4, 50, 51, 52, 53, 100, 101, 102].sort((a, b) => a - b);
  const b = classBreaks(v, 3, 'jenks');
  assert.deepEqual(classCounts(v, b), [4, 4, 3]);
  assert.equal(b[0], 1);
  assert.equal(b[b.length - 1], 102);
});

test('Jenks con muchos valores usa una muestra y sigue cubriendo todo el rango', () => {
  const v = Array.from({ length: JENKS_SAMPLE * 3 }, (_, i) => i);
  const b = classBreaks(v, 5, 'jenks');
  assert.equal(b[0], 0);
  assert.equal(b[b.length - 1], v[v.length - 1]);
  assert.equal(classCounts(v, b).reduce((s, x) => s + x, 0), v.length);
});

test('cortes redondeados usan pasos de 1, 2, 2.5 o 5 por potencia de 10', () => {
  const b = classBreaks([3, 17, 42, 88, 97], 5, 'pretty');
  assert.deepEqual(b, [0, 20, 40, 60, 80, 100]);
});

test('desviación estándar empieza en el mínimo y termina en el máximo', () => {
  const v = [1, 2, 2, 3, 3, 3, 4, 4, 5, 20];
  const b = classBreaks(v, 4, 'stddev');
  assert.equal(b[0], 1);
  assert.equal(b[b.length - 1], 20);
  assert.ok(b.every((x, i) => i === 0 || x > b[i - 1]));
});

test('sin variación o con pocos valores distintos no inventa clases', () => {
  assert.deepEqual(classBreaks([5, 5, 5], 5, 'equal'), [5, 5]);
  assert.equal(classBreaks([1, 1, 2, 2], 5, 'quantile').length - 1 <= 2, true);
  assert.deepEqual(classBreaks([], 5), []);
});

test('classOf ubica cada valor; el máximo cae en la última clase', () => {
  const b = [0, 25, 50, 75, 100];
  assert.equal(classOf(0, b), 0);
  assert.equal(classOf(25, b), 0);
  assert.equal(classOf(26, b), 1);
  assert.equal(classOf(100, b), 3);
  assert.equal(classOf('x', b), -1);
  assert.equal(classOf(150, b), -1);
});

test('etiquetas con la precisión pedida', () => {
  assert.deepEqual(classLabels([0, 1500.5, 3000], 1), ['0.0 – 1,500.5', '1,500.5 – 3,000.0']);
});

test('la rampa da tantos colores como clases, en orden y se puede invertir', () => {
  const c = rampColors(RAMPS.azules.colors, 3);
  assert.deepEqual(c, ['#f7fbff', '#6baed6', '#08306b']);
  assert.deepEqual(rampColors(RAMPS.azules.colors, 3, true), ['#08306b', '#6baed6', '#f7fbff']);
  assert.equal(rampColors(RAMPS.viridis.colors, 9).length, 9);
});

test('valores numéricos y detección de campos numéricos', () => {
  const f = [{ properties: { a: '3', b: 'x', c: null } }, { properties: { a: 1, b: 2, c: '' } }];
  assert.deepEqual(numericValues(f, 'a'), [1, 3]);
  assert.equal(isNumericField(f, 'a'), true);
  assert.equal(isNumericField(f, 'b'), false);
  assert.equal(isNumericField(f, 'c'), false);
});

test('histograma cuenta todos los valores', () => {
  const h = histogram([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 5);
  assert.equal(h.counts.reduce((s, x) => s + x, 0), 11);
  assert.equal(h.counts.length, 5);
});

test('categorías: valores únicos con recuento, numéricas en orden numérico y vacíos al final', () => {
  assert.deepEqual(categories(feats(['b', 'a', 'b', null]), 'v'),
    [{ value: 'a', count: 1 }, { value: 'b', count: 2 }, { value: EMPTY_CATEGORY, count: 1 }]);
  assert.deepEqual(categories(feats([10, 9, 100]), 'v').map(c => c.value), ['9', '10', '100']);
});

test('con más categorías que colores en la paleta, cada categoría tiene un color distinto', () => {
  const pal = PALETTES.qgis.colors;
  const colores = Array.from({ length: 100 }, (_, i) => paletteColor(pal, i));
  assert.deepEqual(colores.slice(0, pal.length), pal);
  assert.equal(new Set(colores).size, 100);
  assert.ok(colores.every(c => /^#[0-9a-f]{6}$/.test(c)));
});

test('cortes manuales: los extremos abiertos se cierran con el mínimo y el máximo de los datos', () => {
  const v = [5.7, 8, 20, 26.7, 156, 1041];
  const b = manualBreaks(v, [null, 10, 25, 100, 500, null]);
  assert.deepEqual(b, [5.7, 10, 25, 100, 500, 1041]);
  assert.deepEqual(classCounts(v, b), [2, 1, 1, 1, 1]);
  assert.deepEqual(manualBreaks([12, 30], [null, 10, 25, null]), [10, 10, 25, 30]);
});

test('reglas: la primera que coincide gana y lo demás va a «resto»', () => {
  const rules = [{ pattern: '^A' }, { pattern: '^\\(A\\)C' }, { pattern: "^C(?!b'|c)" }];
  assert.equal(ruleIndex('Aw0', rules), 0);
  assert.equal(ruleIndex('(A)C(w1)', rules), 1);
  assert.equal(ruleIndex('C(w2)', rules), 2);
  assert.equal(ruleIndex("Cb'(w2)", rules), 3);
  assert.equal(ruleIndex(null, rules), 3);
  assert.deepEqual(ruleCounts([{ properties: { t: 'Aw' } }, { properties: { t: 'BS' } }], 't', rules), [1, 0, 0, 1]);
});

test('una regla con expresión inválida no rompe la simbología', () => {
  assert.equal(compileRule('(sin cerrar'), null);
  assert.equal(ruleIndex('x', [{ pattern: '(sin cerrar' }, { pattern: 'x' }]), 1);
});
