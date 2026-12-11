import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Routes, Route } from 'react-router-dom'

vi.mock('../services/api', () => ({ default: { post: vi.fn(), get: vi.fn() } }))
import api from '../services/api'
import Login from './Login'
import { mensajeLogin } from '../utils/formato'

const renderLogin = () =>
  render(
    <MemoryRouter initialEntries={['/login']}>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/" element={<p>Dashboard cargado</p>} />
      </Routes>
    </MemoryRouter>
  )

async function ingresar(correo = 'admin@grijalva.pe', clave = 'secreta') {
  await userEvent.type(screen.getByPlaceholderText('admin@grijalva.pe'), correo)
  await userEvent.type(screen.getByPlaceholderText('••••••••'), clave)
  await userEvent.click(screen.getByRole('button', { name: /ingresar/i }))
}

describe('Login', () => {
  beforeEach(() => vi.resetAllMocks())

  it('con credenciales correctas guarda el token y entra al dashboard', async () => {
    api.post.mockResolvedValue({ data: { access: 'token-123' } })
    api.get.mockResolvedValue({ data: {} })
    renderLogin()
    await ingresar()
    expect(await screen.findByText('Dashboard cargado')).toBeInTheDocument()
    expect(localStorage.getItem('accessToken')).toBe('token-123')
    expect(api.post).toHaveBeenCalledWith('token/pair', { email: 'admin@grijalva.pe', password: 'secreta' }, { sinRedireccion: true })
  })

  it('con contraseña incorrecta muestra el mensaje y no guarda token', async () => {
    api.post.mockRejectedValue({ response: { status: 401 }, config: { url: 'token/pair' } })
    renderLogin()
    await ingresar()
    expect(await screen.findByText('Correo o contraseña incorrectos.')).toBeInTheDocument()
    expect(localStorage.getItem('accessToken')).toBeNull()
  })

  it('un usuario sin rol de administrador no entra', async () => {
    api.post.mockResolvedValue({ data: { access: 'token-cliente' } })
    api.get.mockRejectedValue({ response: { status: 401 }, config: { url: '/admin/dashboard/stats/' } })
    renderLogin()
    await ingresar()
    expect(await screen.findByText(/no tiene permisos/)).toBeInTheDocument()
    expect(localStorage.getItem('accessToken')).toBeNull()
  })
})

describe('mensajeLogin', () => {
  it('distingue servidor caído y sin conexión', () => {
    expect(mensajeLogin({ response: { status: 500 }, config: {} })).toMatch(/servidor tuvo un problema/)
    expect(mensajeLogin({ message: 'Network Error' })).toMatch(/conexión/)
  })
})
