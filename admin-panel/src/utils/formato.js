/**
 * Utilidades puras del panel (probadas en src/utils/formato.test.js).
 */

/** Convierte una fecha ISO del backend al formato que acepta <input type="datetime-local">. */
export function aInputFechaLocal(iso) {
  if (!iso) return '';
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return '';
  const p = (n) => String(n).padStart(2, '0');
  return `${fecha.getFullYear()}-${p(fecha.getMonth() + 1)}-${p(fecha.getDate())}T${p(fecha.getHours())}:${p(fecha.getMinutes())}`;
}

/** Extrae un mensaje legible de un error de axios (Django Ninja devuelve {detail}). */
export function mensajeDeError(error, porDefecto = 'Ocurrió un error inesperado.') {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail.map((e) => `${e.loc?.slice(-1)?.[0] ?? 'campo'}: ${e.msg}`).join(' | ');
  }
  if (error?.response?.status === 401) return 'Tu sesión expiró. Vuelve a iniciar sesión.';
  if (error?.code === 'ECONNABORTED' || error?.message === 'Network Error') {
    return 'No hay conexión con el servidor. Intenta nuevamente.';
  }
  return porDefecto;
}

/** Siguientes estados permitidos (debe coincidir con backend/operaciones/reglas.py). */
export const TRANSICIONES = {
  PENDIENTE: ['CONFIRMADA', 'RECHAZADA', 'CANCELADA'],
  CONFIRMADA: ['EN_CURSO', 'CANCELADA', 'PENDIENTE'],
  EN_CURSO: ['COMPLETADA'],
  COMPLETADA: [],
  RECHAZADA: [],
  CANCELADA: [],
};

export function estadosPermitidos(actual) {
  return [actual, ...(TRANSICIONES[actual] || [])];
}

/** Validación previa del formulario de reserva del panel. Devuelve un mensaje o null. */
export function validarReservaPanel(datos, vehiculos = []) {
  const inicio = new Date(datos.fecha_hora_inicio);
  const fin = new Date(datos.fecha_hora_fin);
  if (Number.isNaN(inicio.getTime()) || Number.isNaN(fin.getTime())) return 'Indica la fecha y hora de inicio y de fin.';
  if (fin <= inicio) return 'La fecha de fin debe ser posterior a la de inicio.';
  const pasajeros = Number(datos.cantidad_pasajeros);
  if (!Number.isInteger(pasajeros) || pasajeros < 1) return 'La cantidad de pasajeros debe ser al menos 1.';
  if (Number(datos.tarifa_final) < 0) return 'La tarifa no puede ser negativa.';
  if ((datos.origen || '').trim().toLowerCase() === (datos.destino || '').trim().toLowerCase()) {
    return 'El origen y el destino no pueden ser iguales.';
  }
  if (['CONFIRMADA', 'EN_CURSO'].includes(datos.estado_reserva) && (!datos.vehiculo_id || !datos.conductor_id)) {
    return 'Para confirmar o iniciar la reserva asigna vehículo y conductor.';
  }
  const vehiculo = vehiculos.find((v) => v.id === datos.vehiculo_id);
  if (vehiculo?.capacidad && pasajeros > vehiculo.capacidad) {
    return `El vehículo ${vehiculo.placa} solo tiene ${vehiculo.capacidad} asientos.`;
  }
  return null;
}

// Mensaje claro para cada fallo posible al iniciar sesión en el panel.
export function mensajeLogin(err) {
  const status = err?.response?.status;
  const url = err?.config?.url || '';
  if (status === 401 && url.includes('token/pair')) return 'Correo o contraseña incorrectos.';
  if (status === 401) return 'Tu usuario no tiene permisos de administrador.';
  if (!err?.response) return 'No hay conexión con el servidor. Verifica tu internet o intenta en unos minutos.';
  if (status >= 500) return 'El servidor tuvo un problema. Intenta nuevamente en unos minutos.';
  return 'No se pudo iniciar sesión. Intenta nuevamente.';
}
