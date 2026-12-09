import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

vi.mock('../services/api', () => ({ default: { get: vi.fn(), post: vi.fn() } }))
import api from '../services/api'
import Reservas from './Reservas'

window.scrollTo = () => {}

function fechaFutura(dias, hora) {
  const d = new Date()
  d.setDate(d.getDate() + dias)
  d.setHours(hora, 0, 0, 0)
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:00`
}

async function llenarFormulario(cambios = {}) {
  const v = {
    nombre: 'María López', correo: 'maria@example.com', telefono: '987654321',
    origen: 'Aeropuerto', destino: 'Miraflores', inicio: fechaFutura(3, 9), fin: fechaFutura(3, 12), ...cambios,
  }
  const [nombre, correo] = screen.getAllByRole('textbox')
  await userEvent.type(nombre, v.nombre)
  await userEvent.type(correo, v.correo)
  await userEvent.type(screen.getByPlaceholderText('987654321'), v.telefono)
  await userEvent.selectOptions(screen.getByRole('combobox'), 'srv-1')
  await userEvent.type(screen.getByPlaceholderText('Ej. Aeropuerto Jorge Chávez'), v.origen)
  await userEvent.type(screen.getByPlaceholderText('Ej. Hotel Sheraton'), v.destino)
  const [inicio, fin] = document.querySelectorAll('input[type="datetime-local"]')
  fireEvent.change(inicio, { target: { value: v.inicio } })
  fireEvent.change(fin, { target: { value: v.fin } })
  await userEvent.click(screen.getByRole('checkbox'))
}

describe('Formulario de reserva del cliente', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    api.get.mockResolvedValue({ data: [{ id: 'srv-1', nombre: 'Traslados al Aeropuerto' }] })
  })

  it('carga los servicios disponibles', async () => {
    render(<Reservas />)
    expect(await screen.findByRole('option', { name: 'Traslados al Aeropuerto' })).toBeInTheDocument()
  })

  it('no deja enviar sin aceptar el tratamiento de datos', async () => {
    render(<Reservas />)
    expect(screen.getByRole('button', { name: /solicitar propuesta/i })).toBeDisabled()
  })

  it('envía la reserva y muestra el código de seguimiento', async () => {
    api.post.mockResolvedValue({ data: { codigo_reserva: 'MG-2026-0007' } })
    render(<Reservas />)
    await screen.findByRole('option', { name: 'Traslados al Aeropuerto' })
    await llenarFormulario({ telefono: '987 654 321' })
    await userEvent.click(screen.getByRole('button', { name: /solicitar propuesta/i }))

    expect(await screen.findByText('MG-2026-0007')).toBeInTheDocument()
    const [url, payload] = api.post.mock.calls[0]
    expect(url).toBe('reservas')
    expect(payload).toMatchObject({
      cliente_nombre: 'María López', cliente_correo: 'maria@example.com', cliente_telefono: '987654321',
      servicio_id: 'srv-1', origen: 'Aeropuerto', destino: 'Miraflores', cantidad_pasajeros: 1,
    })
  })

  it('bloquea la fecha de fin anterior al inicio sin llamar al servidor', async () => {
    render(<Reservas />)
    await screen.findByRole('option', { name: 'Traslados al Aeropuerto' })
    await llenarFormulario({ fin: fechaFutura(3, 8) })
    await userEvent.click(screen.getByRole('button', { name: /solicitar propuesta/i }))
    // El navegador marca el campo fin como inválido (min = inicio) y no envía
    const fin = document.querySelectorAll('input[type="datetime-local"]')[1]
    expect(fin.validity.rangeUnderflow).toBe(true)
    expect(api.post).not.toHaveBeenCalled()
  })

  it('si el navegador no valida, la validación propia también bloquea', async () => {
    render(<Reservas />)
    await screen.findByRole('option', { name: 'Traslados al Aeropuerto' })
    await llenarFormulario({ destino: 'aeropuerto' })
    fireEvent.submit(document.querySelector('form'))
    expect(await screen.findByText(/origen y el destino no pueden ser iguales/)).toBeInTheDocument()
    expect(api.post).not.toHaveBeenCalled()
  })

  it('muestra el mensaje del servidor si rechaza la reserva', async () => {
    api.post.mockRejectedValue({ response: { status: 400, data: { detail: 'El servicio seleccionado no existe o no está disponible.' } } })
    render(<Reservas />)
    await screen.findByRole('option', { name: 'Traslados al Aeropuerto' })
    await llenarFormulario()
    await userEvent.click(screen.getByRole('button', { name: /solicitar propuesta/i }))
    expect(await screen.findByText(/no existe o no está disponible/)).toBeInTheDocument()
  })

  it('avisa si no hay conexión con el servidor', async () => {
    api.post.mockRejectedValue({ message: 'Network Error' })
    render(<Reservas />)
    await screen.findByRole('option', { name: 'Traslados al Aeropuerto' })
    await llenarFormulario()
    await userEvent.click(screen.getByRole('button', { name: /solicitar propuesta/i }))
    expect(await screen.findByText(/No hay conexión con el servidor/)).toBeInTheDocument()
  })
})
