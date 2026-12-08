/* Crea o reemplaza la cuenta local de administración de DeltaMap (modo sin servidor).
   Genera una contraseña aleatoria fuerte, guarda solo su huella PBKDF2 en web/.env.local (fuera de git) y
   muestra la contraseña una sola vez. Las demás líneas de .env.local (como la clave de MapTiler) no se tocan.

   Uso, desde web/:
     npm run cuenta
     npm run cuenta -- --usuario admin.deltamap --nombre "Administración DeltaMap-CEDESU" --correo persona@uacam.mx
     npm run cuenta -- --salida cuenta-local.txt     (escribe la contraseña en ese archivo en vez de la consola)
*/
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { randomInt } from 'node:crypto';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { huellaClave } from '../src/lib/local-account.js';

const WEB = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const ENV = resolve(WEB, '.env.local');

function args(argv) {
  const o = {};
  for (let i = 0; i < argv.length; i++) {
    const m = /^--([a-z]+)$/.exec(argv[i]);
    if (!m || argv[i + 1] === undefined) throw new Error(`Argumento no válido: ${argv[i]}`);
    o[m[1]] = argv[++i];
  }
  return o;
}

/* 4 grupos de 5 caracteres sin letras ni números ambiguos (0/O, 1/l/I): ~113 bits de entropía */
const ALFABETO = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789';
const generar = () => Array.from({ length: 4 }, () => Array.from({ length: 5 }, () => ALFABETO[randomInt(ALFABETO.length)]).join('')).join('-');

const comillas = v => `"${String(v).replace(/["\\\n\r]/g, '')}"`;

const o = args(process.argv.slice(2));
const usuario = (o.usuario || 'admin.deltamap').trim().toLowerCase();
if (!/^[a-z0-9._-]{3,40}$/.test(usuario)) throw new Error('El usuario admite de 3 a 40 letras minúsculas, números, punto, guion o guion bajo.');
const correo = (o.correo || '').trim().toLowerCase();
if (correo && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(correo)) throw new Error('El correo no es válido.');
const nombre = o.nombre || 'Administración DeltaMap-CEDESU';
const cargo = o.cargo || 'Administración del visualizador cartográfico';

const clave = generar();
const huella = await huellaClave(clave);

const previas = existsSync(ENV) ? readFileSync(ENV, 'utf8').split(/\r?\n/) : [];
const otras = previas.filter(l => !/^\s*(VITE_CUENTA_[A-Z]+=|# Cuenta local de administración)/.test(l));
while (otras.length && otras.at(-1).trim() === '') otras.pop();
const bloque = [
  '# Cuenta local de administración (npm run cuenta). Solo la huella PBKDF2: la contraseña no se guarda.',
  `VITE_CUENTA_USUARIO=${usuario}`,
  `VITE_CUENTA_CORREO=${correo}`,
  `VITE_CUENTA_NOMBRE=${comillas(nombre)}`,
  `VITE_CUENTA_CARGO=${comillas(cargo)}`,
  `VITE_CUENTA_HUELLA=${huella}`
];
writeFileSync(ENV, [...otras, ...(otras.length ? [''] : []), ...bloque, ''].join('\n'), { encoding: 'utf8', mode: 0o600 });

const aviso = [
  'Cuenta local de DeltaMap-CEDESU',
  `Usuario:    ${usuario}${correo ? `  (o ${correo})` : ''}`,
  `Contraseña: ${clave}`,
  '',
  'Guárdala en tu gestor de contraseñas: no se puede recuperar, solo reemplazar con «npm run cuenta».',
  'Reinicia «npm run dev» para que tome la cuenta nueva.'
].join('\n');

if (o.salida) {
  const destino = resolve(WEB, o.salida);
  writeFileSync(destino, `${aviso}\nBorra este archivo cuando la hayas guardado.\n`, { encoding: 'utf8', mode: 0o600 });
  console.log(`Cuenta «${usuario}» guardada en .env.local. La contraseña está en ${destino}.`);
} else {
  console.log(aviso);
}
