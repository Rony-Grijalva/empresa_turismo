import { describe, it, expect } from 'vitest'
import { validarReserva, ahoraParaInput, limpiarTelefono } from './validacion'

const AHORA = new Date(2026, 11, 10, 8, 0)
const valido = {
  nombre: 'María López', correo: 'maria@example.com', telefono: '987 654 321', servicio_id: 'abc',
  origen: 'Aeropuerto', destino: 'Miraflores', fecha_hora_inicio: '2026-12-20T09:00',
  fecha_hora_fin: '2026-12-20T12:00', cantidad_pasajeros: 4,
}

describe('validarReserva', () => {
  it('acepta un formulario correcto', () => {
    expect(validarReserva(valido, AHORA)).toBeNull()
  })

  it.each([
    ['nombre vacío', { nombre: '  ' }, /nombre/],
    ['correo inválido', { correo: 'maria.example.com' }, /correo/],
    ['teléfono corto', { telefono: '98765' }, /teléfono/],
    ['teléfono fijo', { telefono: '014567890' }, /teléfono/],
    ['sin servicio', { servicio_id: '' }, /servicio/],
    ['sin destino', { destino: '' }, /destino/],
    ['origen igual a destino', { destino: 'aeropuerto ' }, /iguales/],
    ['fecha pasada', { fecha_hora_inicio: '2026-12-01T09:00', fecha_hora_fin: '2026-12-01T10:00' }, /pasado/],
    ['fin antes de inicio', { fecha_hora_fin: '2026-12-20T08:00' }, /posterior/],
    ['fin igual a inicio', { fecha_hora_fin: '2026-12-20T09:00' }, /posterior/],
    ['sin fechas', { fecha_hora_inicio: '' }, /fecha/],
    ['cero pasajeros', { cantidad_pasajeros: 0 }, /pasajeros/],
    ['demasiados pasajeros', { cantidad_pasajeros: 101 }, /pasajeros/],
    ['pasajeros decimales', { cantidad_pasajeros: 2.5 }, /pasajeros/],
  ])('rechaza: %s', (_, cambio, error) => {
    expect(validarReserva({ ...valido, ...cambio }, AHORA)).toMatch(error)
  })

  it('acepta el teléfono con prefijo +51', () => {
    expect(validarReserva({ ...valido, telefono: '+51 987-654-321' }, AHORA)).toBeNull()
  })
})

describe('utilidades', () => {
  it('limpiarTelefono quita espacios, guiones y paréntesis', () => {
    expect(limpiarTelefono('(+51) 987-654 321')).toBe('+51987654321')
  })
  it('ahoraParaInput da el formato del input datetime-local', () => {
    expect(ahoraParaInput(new Date(2026, 0, 5, 7, 3))).toBe('2026-01-05T07:03')
  })
})
