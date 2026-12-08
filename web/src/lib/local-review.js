/* Flujo de revisión local (sin servidor de publicación). Con VITE_API_BASE definido al compilar, la condición
   es una constante y el build deja fuera review-demo.js: en producción la revisión es solo la del servidor. */
export const loadReviewDemo = () => (import.meta.env.VITE_API_BASE
  ? Promise.resolve(null)
  : import('./review-demo.js').then(m => m.reviewDemo));
