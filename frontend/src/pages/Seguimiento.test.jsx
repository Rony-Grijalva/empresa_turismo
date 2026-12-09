import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

vi.mock('../services/api', () => ({ default: { get: vi.fn() } }))
import api from '../services/api'
import Seguimiento from './Seguimiento'

describe('Seguimiento de reserva', () => {
  beforeEach(() => vi.resetAllMocks())

  it('convierte el código a mayúsculas y muestra el estado', async () => {
    api.get.mockResolvedValue({ data: {
      codigo_reserva: 'MG-2026-0001', estado_reserva: 'CONFIRMADA', cliente_nombre: 'María',
      servicio_nombre: 'Traslados al Aeropuerto', origen: 'Aeropuerto', destino: 'Miraflores',
      fecha_hora_inicio: '2026-12-20T09:00:00-05:00', cantidad_pasajeros: 4, conductor_nombre: 'Juan Pérez',
    } })
    render(<Seguimiento />)
    await userEvent.type(screen.getByPlaceholderText('Ej. MG-2026-0001'), 'mg-2026-0001')
    await userEvent.click(screen.getByRole('button', { name: 'Consultar' }))
    expect(api.get).toHaveBeenCalledWith('reservas/seguimiento/MG-2026-0001')
    expect(await screen.findByText('Confirmada')).toBeInTheDocument()
    expect(screen.getByText('Juan Pérez')).toBeInTheDocument()
  })

  it('código inexistente muestra un aviso claro', async () => {
    api.get.mockRejectedValue({ response: { status: 404 } })
    render(<Seguimiento />)
    await userEvent.type(screen.getByPlaceholderText('Ej. MG-2026-0001'), 'MG-2026-9999')
    await userEvent.click(screen.getByRole('button', { name: 'Consultar' }))
    expect(await screen.findByText(/No encontramos ninguna reserva/)).toBeInTheDocument()
  })
})
