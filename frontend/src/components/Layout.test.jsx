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
  it('el menú del celular empieza cerrado', () => {
    renderLayout()
    expect(screen.queryByRole('navigation').querySelector('#menu-movil')).toBeNull()
    expect(screen.getByRole('button', { name: 'Abrir menú' })).toHaveAttribute('aria-expanded', 'false')
  })

  it('abre el menú, navega y se cierra solo', async () => {
    renderLayout()
    await userEvent.click(screen.getByRole('button', { name: 'Abrir menú' }))
    const menu = document.getElementById('menu-movil')
    expect(menu).not.toBeNull()
    for (const texto of ['Inicio', 'Nosotros', 'Servicios', 'Flota', 'Clientes', 'Seguimiento', 'Contacto', 'Programa tu Servicio']) {
      expect(within(menu).getByText(texto)).toBeInTheDocument()
    }
    await userEvent.click(within(menu).getByText('Flota'))
    expect(screen.getByText('Página flota')).toBeInTheDocument()
    expect(document.getElementById('menu-movil')).toBeNull()
  })

  it('el botón de WhatsApp apunta al número de la empresa', () => {
    renderLayout()
    expect(screen.getByLabelText('Contactar por WhatsApp')).toHaveAttribute('href', expect.stringContaining('wa.me/51915333035'))
  })
})
