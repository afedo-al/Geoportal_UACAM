import { test } from 'node:test';
import assert from 'node:assert/strict';
import { huellaClave, verificarClave, leerCuenta, coincide } from '../src/lib/local-account.js';

const IT = 100_000;   // el mínimo aceptado, para que la prueba sea rápida

test('la huella valida la contraseña correcta y rechaza las demás', async () => {
  const h = await huellaClave('Clave-De-Prueba-1', { iteraciones: IT });
  assert.match(h, /^pbkdf2_sha256:100000:[\w-]+:[\w-]+$/);
  assert.equal(await verificarClave('Clave-De-Prueba-1', h), true);
  assert.equal(await verificarClave('clave-de-prueba-1', h), false);
  assert.equal(await verificarClave('', h), false);
});

test('la sal es aleatoria: la misma contraseña da huellas distintas', async () => {
  const [a, b] = await Promise.all([huellaClave('x', { iteraciones: IT }), huellaClave('x', { iteraciones: IT })]);
  assert.notEqual(a, b);
});

test('una huella mal formada o débil nunca coincide', async () => {
  for (const h of ['', 'texto', 'sha1:1:a:b', 'pbkdf2_sha256:1000:AAAA:AAAA', 'pbkdf2_sha256:100000:%%:AAAA', null]) {
    assert.equal(await verificarClave('x', h), false, String(h));
  }
});

test('la cuenta se lee del entorno y acepta usuario o correo', async () => {
  assert.equal(leerCuenta({}), null);
  assert.equal(leerCuenta({ VITE_CUENTA_USUARIO: 'admin' }), null);
  const huella = await huellaClave('Segura-123', { iteraciones: IT });
  const c = leerCuenta({ VITE_CUENTA_USUARIO: ' Admin.DeltaMap ', VITE_CUENTA_CORREO: 'Persona@UACAM.mx', VITE_CUENTA_HUELLA: huella });
  assert.equal(c.usuario, 'admin.deltamap');
  assert.equal(c.rol, 'admin');
  assert.equal(c.nombre, 'Administración DeltaMap-CEDESU');
  assert.equal(await coincide('ADMIN.deltamap', 'Segura-123', c), true);
  assert.equal(await coincide('persona@uacam.mx', 'Segura-123', c), true);
  assert.equal(await coincide('otro', 'Segura-123', c), false);
  assert.equal(await coincide('admin.deltamap', 'otra', c), false);
  assert.equal(await coincide('admin.deltamap', 'Segura-123', null), false);
});
