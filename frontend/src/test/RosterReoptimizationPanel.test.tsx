import { describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { runSchedulingJob } from '../api'
import RosterReoptimizationPanel from '../RosterReoptimizationPanel'

vi.mock('../api', () => ({ runSchedulingJob: vi.fn() }))

describe('RosterReoptimizationPanel', () => {
  it('submits the chosen date window and loads the new version', async () => {
    const user = userEvent.setup()
    vi.mocked(runSchedulingJob).mockResolvedValue({
      version_id: 'version-2',
      version_number: 2,
      solver_status: 'OPTIMAL',
      assignment_count: 30,
      preserved_assignment_count: 22,
      full_month_fallback_available: false,
    })
    const onComplete = vi.fn().mockResolvedValue(undefined)
    render(<RosterReoptimizationPanel
      rosterId="roster-1"
      baseVersionId="version-1"
      year={2026}
      month={12}
      onComplete={onComplete}
      onFullMonthFallback={vi.fn().mockResolvedValue(undefined)}
    />)

    await user.clear(screen.getByLabelText('From'))
    await user.type(screen.getByLabelText('From'), '2026-12-03')
    await user.clear(screen.getByLabelText('Through'))
    await user.type(screen.getByLabelText('Through'), '2026-12-05')
    await user.click(screen.getByRole('button', { name: 'Re-optimize range' }))

    await waitFor(() => expect(onComplete).toHaveBeenCalledWith('version-2'))
    expect(runSchedulingJob).toHaveBeenCalledWith('/rosters/roster-1/reoptimize', {
      base_version_id: 'version-1',
      start_date: '2026-12-03',
      end_date: '2026-12-05',
      time_limit_seconds: 30,
    }, expect.any(Function))
    expect(screen.getByText('22 assignments kept outside the range.')).toBeInTheDocument()
  })
})
