import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import RosterCalendar from '../RosterCalendar'

afterEach(cleanup)

describe('monthly roster calendar', () => {
  it('shows a selected day with its assignments, leave and conflict details', () => {
    render(<RosterCalendar
      year={2026}
      month={1}
      assignments={[{ id: 'a1', employee_id: 'e1', date: '2026-01-02', employee: { full_name: 'Alex Kim' }, pod: { name: 'Pod A' }, brand: { name: 'Northwind' }, process: { name: 'Support' }, shift: { id: 's1', name: 'Early' } }]}
      conflicts={[{ date: '2026-01-02', severity: 'critical', type: 'coverage_gap', description: 'Coverage is short by one person.' }]}
      employees={[{ id: 'e1', full_name: 'Alex Kim', weekly_off_days: [0] }]}
      leaves={[{ employee_id: 'e1', start_date: '2026-01-02', end_date: '2026-01-02', status: 'approved', leave_type: 'planned' }]}
      holidays={[{ date: '2026-01-01', name: 'New Year', region: 'Demo' }]}
      shifts={[{ id: 's1', name: 'Early' }]}
      shiftFilter=""
      onShiftFilter={() => undefined}
      statusFilter="all"
      onStatusFilter={() => undefined}
      onPreviousMonth={() => undefined}
      onNextMonth={() => undefined}
      hasRoster
    />)

    fireEvent.click(screen.getByRole('gridcell', { name: /2026-01-02/ }))
    expect(screen.getByText('Alex Kim')).toBeInTheDocument()
    expect(screen.getByText(/Approved planned leave/)).toBeInTheDocument()
    expect(screen.getByText(/Coverage is short by one person/)).toBeInTheDocument()
    expect(screen.getByText(/Northwind \/ Support/)).toBeInTheDocument()
  })

  it('exposes previous and next month controls', () => {
    const previous = vi.fn()
    const next = vi.fn()
    render(<RosterCalendar year={2026} month={1} assignments={[]} conflicts={[]} employees={[]} leaves={[]} holidays={[]} shifts={[]} shiftFilter="" onShiftFilter={() => undefined} statusFilter="all" onStatusFilter={() => undefined} onPreviousMonth={previous} onNextMonth={next} hasRoster={false} />)
    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))
    fireEvent.click(screen.getByRole('button', { name: 'Next month' }))
    expect(previous).toHaveBeenCalledOnce()
    expect(next).toHaveBeenCalledOnce()
  })
})
