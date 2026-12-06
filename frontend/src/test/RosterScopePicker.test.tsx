import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import RosterScopePicker from '../RosterScopePicker'

describe('RosterScopePicker', () => {
  it('lets a manager select a brand for a scoped roster', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<RosterScopePicker brands={[{ id: 'urbanwear', name: 'UrbanWear' }]} selectedIds={[]} onChange={onChange} />)

    await user.click(screen.getByText('All active brands', { selector: 'summary' }))
    await user.click(screen.getByRole('checkbox', { name: 'UrbanWear' }))

    expect(onChange).toHaveBeenCalledWith(['urbanwear'])
  })
})
