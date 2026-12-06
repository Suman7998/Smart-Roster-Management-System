import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import UserManagementPage from '../UserManagementPage'

vi.mock('../auth', () => ({
  useAuth: () => ({ user: { id: 'manager-1', email: 'manager@example.test', role: 'super_admin' } }),
}))

describe('user management employee options', () => {
  it('uses the shared paginated employee query shape without crashing', () => {
    const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } })
    client.setQueryData(['users'], [{ id: 'manager-1', email: 'manager@example.test', full_name: 'Manager', role: 'super_admin', employee_id: null, active: true }])
    client.setQueryData(['employees-options'], { items: [{ id: 'employee-1', full_name: 'Avery Employee', employee_code: 'DS-001' }] })

    render(<QueryClientProvider client={client}><UserManagementPage /></QueryClientProvider>)

    expect(screen.getByRole('heading', { name: 'Users & roles' })).toBeInTheDocument()
    expect(screen.getByText('1 organization users')).toBeInTheDocument()
    expect(screen.getByRole('option', { name: 'Avery Employee · DS-001' })).toBeInTheDocument()
  })
})
