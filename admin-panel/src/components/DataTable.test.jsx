import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import DataTable from './DataTable'

const columnas = [
  { header: 'Código', accessor: 'codigo' },
  { header: 'Estado', render: (fila) => <b>{fila.estado}</b> },
]
const datos = [{ id: 1, codigo: 'MG-2026-0001', estado: 'PENDIENTE' }]

describe('DataTable', () => {
  it('muestra encabezados y filas', () => {
    render(<DataTable columns={columnas} data={datos} />)
    expect(screen.getByText('Código')).toBeInTheDocument()
    expect(screen.getByText('MG-2026-0001')).toBeInTheDocument()
    expect(screen.getByText('PENDIENTE').tagName).toBe('B')
  })

  it('muestra un aviso cuando no hay datos', () => {
    render(<DataTable columns={columnas} data={[]} />)
    expect(screen.getByText('No hay datos disponibles')).toBeInTheDocument()
  })

  it('llama a ver, editar y eliminar con la fila correcta', async () => {
    const onView = vi.fn(), onEdit = vi.fn(), onDelete = vi.fn()
    render(<DataTable columns={columnas} data={datos} onView={onView} onEdit={onEdit} onDelete={onDelete} />)
    await userEvent.click(screen.getByTitle('Ver Detalle'))
    await userEvent.click(screen.getByTitle('Editar'))
    await userEvent.click(screen.getByTitle('Eliminar'))
    expect(onView).toHaveBeenCalledWith(datos[0])
    expect(onEdit).toHaveBeenCalledWith(datos[0])
    expect(onDelete).toHaveBeenCalledWith(datos[0])
  })

  it('pagina y deshabilita los botones en los extremos', async () => {
    const onPageChange = vi.fn()
    render(<DataTable columns={columnas} data={datos} pagination={{ page: 1, limit: 10, totalItems: 25 }} onPageChange={onPageChange} />)
    expect(screen.getByText(/25 registros/)).toBeInTheDocument()
    const [anterior, siguiente] = screen.getAllByRole('button')
    expect(anterior).toBeDisabled()
    await userEvent.click(siguiente)
    expect(onPageChange).toHaveBeenCalledWith(2)
  })
})
