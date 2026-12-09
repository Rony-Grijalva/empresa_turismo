import { describe, it, expect } from 'vitest'
import { aInputFechaLocal, mensajeDeError, estadosPermitidos, validarReservaPanel } from './formato'

describe('aInputFechaLocal', () => {
  it('convierte el ISO del backend al formato del input datetime-local', () => {
    const iso = new Date(2026, 11, 20, 9, 5).toISOString()
    expect(aInputFechaLocal(iso)).toBe('2026-12-20T09:05')
  })
  it('devuelve vacío si no hay fecha o es inválida', () => {
    expect(aInputFechaLocal(null)).toBe('')
    expect(aInputFechaLocal('no-es-fecha')).toBe('')
  })
})

describe('mensajeDeError', () => {
  it('usa el detalle de texto que envía el backend', () => {
    const err = { response: { status: 409, data: { detail: 'El vehículo ABC-123 ya está asignado' } } }
    expect(mensajeDeError(err)).toBe('El vehículo ABC-123 ya está asignado')
  })
  it('une los errores de validación 422 de Django Ninja', () => {
    const err = { response: { status: 422, data: { detail: [{ loc: ['body', 'payload', 'origen'], msg: 'Field required' }] } } }
    expect(mensajeDeError(err)).toBe('origen: Field required')
  })
  it('explica la falta de conexión', () => {
    expect(mensajeDeError({ message: 'Network Error' })).toMatch(/conexión/)
  })
  it('usa el mensaje por defecto si no hay detalle', () => {
    expect(mensajeDeError({ response: { status: 500, data: {} } }, 'Falló')).toBe('Falló')
  })
})

describe('estadosPermitidos', () => {
  it('coincide con las transiciones del backend', () => {
    expect(estadosPermitidos('PENDIENTE')).toEqual(['PENDIENTE', 'CONFIRMADA', 'RECHAZADA', 'CANCELADA'])
    expect(estadosPermitidos('EN_CURSO')).toEqual(['EN_CURSO', 'COMPLETADA'])
    expect(estadosPermitidos('COMPLETADA')).toEqual(['COMPLETADA'])
  })
})

describe('validarReservaPanel', () => {
  const base = {
    fecha_hora_inicio: '2026-12-20T09:00', fecha_hora_fin: '2026-12-20T12:00', cantidad_pasajeros: 10,
    tarifa_final: 300, origen: 'Lima', destino: 'Ica', estado_reserva: 'PENDIENTE', vehiculo_id: '', conductor_id: '',
  }
  const vehiculos = [{ id: 'v1', placa: 'ABC-123', capacidad: 15 }]

  it('acepta una reserva válida', () => {
    expect(validarReservaPanel(base, vehiculos)).toBeNull()
  })
  it.each([
    [{ fecha_hora_fin: '2026-12-20T08:00' }, /posterior/],
    [{ fecha_hora_inicio: '' }, /fecha/],
    [{ cantidad_pasajeros: 0 }, /pasajeros/],
    [{ tarifa_final: -1 }, /negativa/],
    [{ destino: ' lima ' }, /iguales/],
    [{ estado_reserva: 'CONFIRMADA' }, /vehículo y conductor/],
    [{ vehiculo_id: 'v1', conductor_id: 'c1', cantidad_pasajeros: 20 }, /15 asientos/],
  ])('rechaza %o', (cambio, error) => {
    expect(validarReservaPanel({ ...base, ...cambio }, vehiculos)).toMatch(error)
  })
})
