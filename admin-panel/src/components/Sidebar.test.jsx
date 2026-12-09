import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import Sidebar from './Sidebar'

const renderSidebar = (props = {}, ruta = '/reservas') =>
  render(
    <MemoryRouter initialEntries={[ruta]}>
      <Routes>
        <Route path="*" element={<Sidebar {...props} />} />
      </Routes>
    </MemoryRouter>
  )

describe('Sidebar', () => {
  it('muestra todas las secciones del panel', () => {
    renderSidebar()
    for (const texto of ['Dashboard', 'Reservas', 'Flota y Mantenimiento', 'Usuarios', 'Conductores', 'Mensajes', 'Configuración']) {
      expect(screen.getByText(texto)).toBeInTheDocument()
    }
  })

  it('resalta la página actual', () => {
    renderSidebar({}, '/reservas')
    expect(screen.getByText('Reservas').closest('a')).toHaveClass('bg-slate-800')
    expect(screen.getByText('Dashboard').closest('a')).not.toHaveClass('bg-slate-800')
  })

  it('en celular está oculto y se muestra al abrir', () => {
    const { rerender } = renderSidebar({ abierto: false })
    expect(screen.getByRole('complementary')).toHaveClass('-translate-x-full')
    rerender(
      <MemoryRouter><Sidebar abierto={true} /></MemoryRouter>
    )
    expect(screen.getByRole('complementary')).toHaveClass('translate-x-0')
  })

  it('se cierra al navegar a otra sección', async () => {
    const onCerrar = vi.fn()
    renderSidebar({ abierto: true, onCerrar })
    onCerrar.mockClear()
    await userEvent.click(screen.getByText('Mensajes'))
    expect(onCerrar).toHaveBeenCalled()
  })

  it('cerrar sesión borra el token', async () => {
    localStorage.setItem('accessToken', 'abc')
    renderSidebar()
    await userEvent.click(screen.getByText('Cerrar Sesión'))
    expect(localStorage.getItem('accessToken')).toBeNull()
  })
})
