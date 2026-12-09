/**
 * Validaciones del formulario de reserva del cliente (las mismas reglas que el
 * backend en operaciones/reglas.py, para avisar antes de enviar).
 */
export const RE_CORREO = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
export const RE_TELEFONO = /^(\+?51)?9\d{8}$/;

export function limpiarTelefono(valor) {
  return (valor || '').replace(/[\s\-()]/g, '');
}

/** Valor mínimo para <input type="datetime-local"> (ahora, en hora local). */
export function ahoraParaInput(ahora = new Date()) {
  const p = (n) => String(n).padStart(2, '0');
  return `${ahora.getFullYear()}-${p(ahora.getMonth() + 1)}-${p(ahora.getDate())}T${p(ahora.getHours())}:${p(ahora.getMinutes())}`;
}

/** Devuelve el primer error encontrado o null si el formulario es válido. */
export function validarReserva(f, ahora = new Date()) {
  if (!(f.nombre || '').trim()) return 'Ingresa tu nombre completo.';
  if (!RE_CORREO.test((f.correo || '').trim())) return 'Ingresa un correo electrónico válido.';
  if (!RE_TELEFONO.test(limpiarTelefono(f.telefono))) return 'El teléfono debe tener 9 dígitos y empezar con 9.';
  if (!f.servicio_id) return 'Selecciona un servicio.';
  if (!(f.origen || '').trim() || !(f.destino || '').trim()) return 'Indica el punto de recojo y el destino.';
  if (f.origen.trim().toLowerCase() === f.destino.trim().toLowerCase()) return 'El origen y el destino no pueden ser iguales.';
  const inicio = new Date(f.fecha_hora_inicio);
  const fin = new Date(f.fecha_hora_fin);
  if (Number.isNaN(inicio.getTime()) || Number.isNaN(fin.getTime())) return 'Indica la fecha y hora de inicio y de fin.';
  if (inicio < ahora) return 'La fecha de inicio no puede estar en el pasado.';
  if (fin <= inicio) return 'La fecha de fin debe ser posterior a la de inicio.';
  const pasajeros = Number(f.cantidad_pasajeros);
  if (!Number.isInteger(pasajeros) || pasajeros < 1 || pasajeros > 100) return 'La cantidad de pasajeros debe estar entre 1 y 100.';
  return null;
}
