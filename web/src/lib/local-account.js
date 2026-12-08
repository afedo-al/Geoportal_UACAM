/* Cuenta de administración local: SOLO para trabajar sin el servicio de publicación (npm run dev).
   La contraseña nunca se guarda: en web/.env.local (fuera de git) solo hay su huella PBKDF2-SHA-256 con sal
   aleatoria, generada con «npm run cuenta». Este módulo se carga con import() dinámico únicamente cuando
   DEMO_LOCAL es verdadero (ver stores/session.js), así que el build de producción no lo incluye.
   En el servidor las cuentas son de Django: se crean con «manage.py crear_usuario» (backend/README.md). */

const PREFIJO = 'pbkdf2_sha256';
export const ITERACIONES = 600_000;   // recomendación de OWASP para PBKDF2-HMAC-SHA-256

const enc = new TextEncoder();
const aB64 = bytes => btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const deB64 = s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));

async function derivar(clave, sal, iteraciones) {
  const llave = await crypto.subtle.importKey('raw', enc.encode(String(clave)), 'PBKDF2', false, ['deriveBits']);
  return new Uint8Array(await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt: sal, iterations: iteraciones }, llave, 256));
}

/* Huella «pbkdf2_sha256:iteraciones:sal:hash» (base64url). Se separa con «:» porque Vite expande «$» en los .env. */
export async function huellaClave(clave, { iteraciones = ITERACIONES, sal = crypto.getRandomValues(new Uint8Array(16)) } = {}) {
  return [PREFIJO, iteraciones, aB64(sal), aB64(await derivar(clave, sal, iteraciones))].join(':');
}

/* Compara en tiempo constante; una huella mal formada nunca coincide */
export async function verificarClave(clave, huella) {
  const [prefijo, it, sal, hash] = String(huella || '').split(':');
  const iteraciones = Number(it);
  if (prefijo !== PREFIJO || !Number.isInteger(iteraciones) || iteraciones < 100_000 || !sal || !hash) return false;
  let esperado, obtenido;
  try { esperado = deB64(hash); obtenido = await derivar(clave, deB64(sal), iteraciones); } catch { return false; }
  if (esperado.length !== obtenido.length) return false;
  let dif = 0;
  for (let i = 0; i < esperado.length; i++) dif |= esperado[i] ^ obtenido[i];
  return dif === 0;
}

/* Lee la cuenta de las variables VITE_CUENTA_* (null si falta el usuario o la huella) */
export function leerCuenta(env = import.meta.env || {}) {
  const usuario = String(env.VITE_CUENTA_USUARIO || '').trim().toLowerCase();
  const huella = String(env.VITE_CUENTA_HUELLA || '').trim();
  if (!usuario || !huella) return null;
  return Object.freeze({
    usuario,
    correo: String(env.VITE_CUENTA_CORREO || '').trim().toLowerCase(),
    nombre: String(env.VITE_CUENTA_NOMBRE || '').trim() || 'Administración DeltaMap-CEDESU',
    cargo: String(env.VITE_CUENTA_CARGO || '').trim() || 'Administración del visualizador cartográfico',
    rol: 'admin',
    huella
  });
}

export const CUENTA = leerCuenta();

/* Usuario o correo, sin distinguir mayúsculas. La clave se deriva siempre, aunque el usuario no exista,
   para que la respuesta tarde lo mismo y no revele qué cuentas hay. */
export async function coincide(usuario, clave, cuenta = CUENTA) {
  const u = String(usuario || '').trim().toLowerCase();
  const claveOk = await verificarClave(clave, cuenta?.huella);
  return !!cuenta && (u === cuenta.usuario || (!!cuenta.correo && u === cuenta.correo)) && claveOk;
}
