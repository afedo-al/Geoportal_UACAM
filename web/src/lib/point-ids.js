/* Identificadores de los puntos de campo: solo letras, números, punto, guion y guion bajo; nunca nombres
   reservados de objetos. Los que faltan o se repiten se reemplazan, para que editar o borrar un punto no
   afecte a otro. Sin dependencias del navegador: se prueba con `npm test`. */
export const ID_OK = /^(?!__proto__$|constructor$|prototype$)[\w.-]{1,40}$/;

let seq = 0;
export function normalizeIds(points, taken = []) {
  const seen = new Set(taken);
  return points.map(p => {
    let id = p.id;
    while (!id || !ID_OK.test(id) || seen.has(id)) id = `P-${Date.now().toString(36)}-${(++seq).toString(36)}`;
    seen.add(id);
    return id === p.id ? p : { ...p, id };
  });
}

/* Siguiente identificador «P-001», «P-002»…: uno más que el mayor ya usado (no el número de puntos, que baja al
   borrar y repetiría un identificador existente) y nunca uno ocupado */
export function nextPointId(ids) {
  const usados = new Set(ids);
  let n = 0;
  for (const id of usados) {
    const m = /^P-(\d+)$/.exec(String(id));
    if (m) n = Math.max(n, Number(m[1]));
  }
  let id;
  do { id = `P-${String(++n).padStart(3, '0')}`; } while (usados.has(id));
  return id;
}
