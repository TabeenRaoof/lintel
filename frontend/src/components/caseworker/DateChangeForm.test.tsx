import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { changeApplicationDate } from '../../api'
import { DateChangeForm } from './DateChangeForm'

vi.mock('../../api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../api')>()),
  changeApplicationDate: vi.fn(),
}))

const changeDate = vi.mocked(changeApplicationDate)

beforeEach(() => {
  changeDate.mockReset()
})

function renderForm() {
  const onSaved = vi.fn()
  const onCancel = vi.fn()
  render(
    <DateChangeForm applicationId={3} currentDate="2026-03-01" onSaved={onSaved} onCancel={onCancel} />,
  )
  return { onSaved, onCancel }
}

describe('DateChangeForm', () => {
  it('needs a reason before changing the date (decision 30)', async () => {
    const { onSaved } = renderForm()

    fireEvent.change(screen.getByLabelText('New application date'), { target: { value: '2026-02-15' } })
    await userEvent.click(screen.getByRole('button', { name: 'Save date' }))

    expect(screen.getByRole('alert').textContent).toMatch(/Add a note explaining the change/)
    expect(changeDate).not.toHaveBeenCalled()
    expect(onSaved).not.toHaveBeenCalled()
  })

  it('saves the new date with the reason', async () => {
    changeDate.mockResolvedValue({ application_date: '2026-02-15' })
    const { onSaved } = renderForm()

    fireEvent.change(screen.getByLabelText('New application date'), { target: { value: '2026-02-15' } })
    await userEvent.type(
      screen.getByLabelText('Reason for the change (required)'),
      'Paper application received Feb 15',
    )
    await userEvent.click(screen.getByRole('button', { name: 'Save date' }))

    expect(changeDate).toHaveBeenCalledWith(3, '2026-02-15', 'Paper application received Feb 15')
    expect(onSaved).toHaveBeenCalledOnce()
  })

  it('can be cancelled without saving', async () => {
    const { onCancel } = renderForm()

    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))

    expect(onCancel).toHaveBeenCalledOnce()
    expect(changeDate).not.toHaveBeenCalled()
  })
})
