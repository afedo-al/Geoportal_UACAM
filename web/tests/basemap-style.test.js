import test from 'node:test';
import assert from 'node:assert/strict';
import { adaptarFuentes, fuenteEquivalente, urlDelEstilo } from '../src/lib/basemap-style.js';

test('conserva el peso y quita la cursiva (el sitio solo sirve Inter recta)', () => {
  assert.equal(fuenteEquivalente('Metropolis Semi Bold Italic'), 'Inter Variable Semi Bold');
  assert.equal(fuenteEquivalente('Metropolis Medium'), 'Inter Variable Medium');
  assert.equal(fuenteEquivalente('Noto Sans Bold'), 'Inter Variable Bold');
  assert.equal(fuenteEquivalente('Metropolis'), 'Inter Variable Regular');
  assert.equal(fuenteEquivalente('noto_sans_italic'), 'Inter Variable Regular');
});

test('reescribe las pilas de fuentes, también dentro de expresiones, y no toca lo demás', () => {
  const estilo = {
    version: 8,
    sources: { s: { type: 'vector', url: 'https://api.maptiler.com/tiles/v3/tiles.json?key=k' } },
    layers: [
      { id: 'fondo', type: 'background', paint: { 'background-color': '#fff' } },
      { id: 'ciudades', type: 'symbol', layout: { 'text-font': ['Metropolis Medium', 'Noto Sans Regular'], 'text-field': '{name}' } },
      { id: 'paises', type: 'symbol', layout: { 'text-font': ['step', ['zoom'], ['literal', ['Metropolis Regular']], 6, ['literal', ['Metropolis Bold']]] } }
    ]
  };
  const nuevo = adaptarFuentes(estilo);
  assert.deepEqual(nuevo.layers[1].layout['text-font'], ['Inter Variable Medium', 'Inter Variable Regular']);
  assert.deepEqual(nuevo.layers[2].layout['text-font'],
    ['step', ['zoom'], ['literal', ['Inter Variable Regular']], 6, ['literal', ['Inter Variable Bold']]]);
  assert.equal(nuevo.layers[1].layout['text-field'], '{name}');
  assert.deepEqual(nuevo.layers[0], estilo.layers[0]);
  assert.deepEqual(estilo.layers[1].layout['text-font'], ['Metropolis Medium', 'Noto Sans Regular']);   // el original no cambia
});

test('la URL del estilo escapa el id y la clave', () => {
  assert.equal(urlDelEstilo('01a2-b', 'a&b'), 'https://api.maptiler.com/maps/01a2-b/style.json?key=a%26b');
});
