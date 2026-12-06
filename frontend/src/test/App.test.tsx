import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { AuthProvider } from '../auth'
import App from '../App'

describe('application shell', () => {
  it('shows the sign-in experience for an unauthenticated visitor', async () => {
    const client = new QueryClient()
    render(<QueryClientProvider client={client}><AuthProvider><MemoryRouter initialEntries={['/']}><App /></MemoryRouter></AuthProvider></QueryClientProvider>)
    expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeInTheDocument()
    expect(screen.getByLabelText('Email address')).toBeInTheDocument()
  })

  it('explains expired Supabase email links and removes the stale URL fragment', async () => {
    window.history.replaceState({}, '', '/#error=access_denied&error_code=otp_expired&error_description=Email+link+is+invalid+or+has+expired&sb=')
    const client = new QueryClient()
    render(<QueryClientProvider client={client}><AuthProvider><MemoryRouter initialEntries={['/']}><App /></MemoryRouter></AuthProvider></QueryClientProvider>)
    expect(await screen.findByText(/This email link has expired or was already used/i)).toBeInTheDocument()
    expect(window.location.hash).toBe('')
  })
})
