import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, overrideDocument } from '../../api'
import { OverrideForm } from './OverrideForm'

vi.mock('../../api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../api')>()),
  overrideDocument: vi.fn(),
}))

const override = vi.mocked(overrideDocument)

beforeEach(() => {
  override.mockReset()
})

describe('OverrideForm', () => {
  it('refuses to save without a note', async () => {
    const onSaved = vi.fn()
    render(<OverrideForm documentId={7} onSaved={onSaved} />)

    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))

    expect(screen.getByRole('alert').textContent).toMatch(/Add a note/)
    expect(override).not.toHaveBeenCalled()
    expect(onSaved).not.toHaveBeenCalled()
  })

  it('sends the decision with the trimmed note', async () => {
    override.mockResolvedValue({ ok: true })
    const onSaved = vi.fn()
    render(<OverrideForm documentId={7} onSaved={onSaved} />)

    await userEvent.type(screen.getByLabelText('Decision note (required)'), '  Spoke to applicant  ')
    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))

    expect(override).toHaveBeenCalledWith(7, 'reject', 'Spoke to applicant')
    expect(onSaved).toHaveBeenCalledOnce()
  })

  it("shows the server's message when the server refuses", async () => {
    override.mockRejectedValue(new ApiError(422, 'The note is too short.'))
    const onSaved = vi.fn()
    render(<OverrideForm documentId={7} onSaved={onSaved} />)

    await userEvent.type(screen.getByLabelText('Decision note (required)'), 'Looks fine')
    await userEvent.click(screen.getByRole('button', { name: 'Accept' }))

    expect((await screen.findByRole('alert')).textContent).toBe('The note is too short.')
    expect(onSaved).not.toHaveBeenCalled()
  })
})
