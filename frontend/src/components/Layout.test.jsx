import { describe, it, expect } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import Layout from './Layout'

window.scrollTo = () => {}

const renderLayout = (ruta = '/') =>
  render(
    <MemoryRouter initialEntries={[ruta]}>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<p>Página inicio</p>} />
          <Route path="/flota" element={<p>Página flota</p>} />
        </Route>
      </Routes>
    </MemoryRouter>
  )

describe('Layout (menú del sitio)', () => {
  it('en el celular las secciones se ven siempre, sin abrir ningún menú', () => {
    renderLayout()
    const barra = document.getElementById('menu-movil')
    expect(barra).not.toBeNull()
    for (const texto of ['Inicio', 'Nosotros', 'Servicios', 'Flota', 'Clientes', 'Seguimiento', 'Contacto']) {
      expect(within(barra).getByText(texto)).toBeInTheDocument()
    }
    expect(screen.getByRole('link', { name: 'Reservar' })).toHaveAttribute('href', '/reservas')
  })

  it('tocar una sección navega y la marca como activa', async () => {
    renderLayout()
    const barra = document.getElementById('menu-movil')
    await userEvent.click(within(barra).getByText('Flota'))
    expect(screen.getByText('Página flota')).toBeInTheDocument()
    expect(within(document.getElementById('menu-movil')).getByText('Flota').closest('a')).toHaveAttribute('aria-current', 'page')
  })

  it('el botón de WhatsApp apunta al número de la empresa', () => {
    renderLayout()
    expect(screen.getByLabelText('Contactar por WhatsApp')).toHaveAttribute('href', expect.stringContaining('wa.me/51915333035'))
  })
})
