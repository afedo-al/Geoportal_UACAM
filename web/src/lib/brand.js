/* Colores de la UACAM para lo que se dibuja en el mapa (OpenLayers no lee variables CSS).
   Son los mismos valores que los tokens de styles/main.css: si cambia uno, cambia el otro. */
export const BRAND = {
  navy: '#001f46',      // --navy-900: azul UACAM
  navy700: '#0d3d7a',   // --navy-700: acción primaria y estilo por omisión de las capas
  gold: '#ffc400',      // --gold-500: oro UACAM
  white: '#ffffff',
  lineStrong: '#c4ccd8' // --line-strong: entidades sin valor en una simbología
};

/* '#rrggbb' → 'rgba(r,g,b,a)' */
export function alpha(hex, a) {
  const h = String(hex).replace('#', '');
  const n = parseInt(h.length === 3 ? h.replace(/./g, c => c + c) : h.slice(0, 6), 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
}
