import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, uploadToSlot } from '../../api'
import type { ApplicantSlot } from '../../types'
import { SlotCard } from './SlotCard'

vi.mock('../../api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../api')>()),
  uploadToSlot: vi.fn(),
}))

const upload = vi.mocked(uploadToSlot)

const EMPTY_SLOT: ApplicantSlot = {
  id: 11,
  slot: 'A',
  label: 'Notice of Assessment',
  required: true,
  years: [2024],
  document: null,
}
const ID_SLOT: ApplicantSlot = {
  id: 14,
  slot: 'I',
  label: 'ID or status document',
  required: false,
  years: [],
  document: null,
}

function pdf(name = 'noa.pdf') {
  return new File(['%PDF-1.7'], name, { type: 'application/pdf' })
}

beforeEach(() => {
  upload.mockReset()
})

// applyAccept: false lets a test pick a file the chooser would normally hide, to check our own
// type check (some phones and browsers ignore the accept attribute).
function setup() {
  const onUploaded = vi.fn()
  render(<SlotCard token="tok" slot={EMPTY_SLOT} onUploaded={onUploaded} />)
  return { user: userEvent.setup({ applyAccept: false }), onUploaded }
}

describe('SlotCard', () => {
  it('names the tax year the slot needs', () => {
    setup()
    expect(screen.getByRole('heading').textContent).toBe('Notice of Assessment for tax year 2024')
  })

  it('names an optional slot, and saves what is uploaded there without a check', async () => {
    upload.mockResolvedValue({ status: 'ok', messages: [], detected_year: null, document_id: 8 })
    render(<SlotCard token="tok" slot={ID_SLOT} onUploaded={vi.fn()} />)
    const user = userEvent.setup()
    expect(screen.getByRole('heading').textContent).toBe('ID or status document')
    expect(screen.getByText('Optional. Add it if you have one.')).toBeTruthy()

    await user.upload(screen.getByLabelText('Choose files'), pdf('licence.pdf'))
    await user.click(screen.getByRole('button', { name: 'Upload 1 file' }))

    expect(upload).toHaveBeenCalledWith('tok', 14, [expect.any(File)])
    expect(await screen.findByText('Saved')).toBeTruthy()
    expect(screen.queryByText(/Looks good/)).toBeNull()
  })

  it('offers the documents on file as one PDF to download, and nothing to download before', () => {
    const onFile: ApplicantSlot = {
      ...EMPTY_SLOT,
      document: { uploaded_at: '2026-11-02T20:00:00Z', files: 2, status: 'ok', messages: [] },
    }
    const { rerender } = render(<SlotCard token="tok" slot={EMPTY_SLOT} onUploaded={vi.fn()} />)
    expect(screen.queryByRole('link', { name: 'Download as one PDF' })).toBeNull()

    rerender(<SlotCard token="tok" slot={onFile} onUploaded={vi.fn()} />)
    const link = screen.getByRole('link', { name: 'Download as one PDF' })
    expect(link.getAttribute('href')).toBe('/api/apply/tok/slots/11/pdf')
    expect(link.hasAttribute('download')).toBe(true)
  })

  it('refuses file types the server would refuse, before uploading', async () => {
    const { user } = setup()

    await user.upload(
      screen.getByLabelText('Choose files'),
      new File(['x'], 'notes.docx', { type: 'application/vnd.openxmlformats-officedocument' }),
    )

    expect(screen.getByRole('alert').textContent).toMatch(/notes\.docx: only PDF, JPG, PNG and HEIC/)
    expect(screen.queryByRole('button', { name: /Upload and check/ })).toBeNull()
  })

  it('accepts photos taken on an iPhone (HEIC, the camera default), even with no type set', async () => {
    upload.mockResolvedValue({ status: 'ok', messages: [], detected_year: 2024, document_id: 7 })
    const { user } = setup()
    // Some browsers report HEIC with an empty type; the name is enough.
    const photos = [
      new File(['heic'], 'IMG_0001.HEIC', { type: 'image/heic' }),
      new File(['heic'], 'IMG_0002.HEIC', { type: '' }),
    ]

    await user.upload(screen.getByLabelText('Choose files'), photos)
    expect(screen.queryByRole('alert')).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Upload and check 2 files' }))

    expect(upload).toHaveBeenCalledWith('tok', 11, photos)
    expect(await screen.findByText('Looks good — tax year 2024 found')).toBeTruthy()
  })

  it('shows the plain-language warning and offers a replacement', async () => {
    upload.mockResolvedValue({
      status: 'warning',
      messages: ['This looks like a T4 slip, not a Notice of Assessment.'],
      detected_year: null,
      document_id: 5,
    })
    const { user, onUploaded } = setup()
    const file = pdf('t4.pdf')

    await user.upload(screen.getByLabelText('Choose files'), file)
    await user.click(screen.getByRole('button', { name: 'Upload and check 1 file' }))

    expect(upload).toHaveBeenCalledWith('tok', 11, [file])
    expect(await screen.findByText('This looks like a T4 slip, not a Notice of Assessment.')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Upload a different file' })).toBeTruthy()
    expect(onUploaded).toHaveBeenCalledOnce()
  })

  it('says which year it found when the document looks right', async () => {
    upload.mockResolvedValue({ status: 'ok', messages: [], detected_year: 2024, document_id: 6 })
    const { user } = setup()

    await user.upload(screen.getByLabelText('Choose files'), pdf())
    await user.click(screen.getByRole('button', { name: 'Upload and check 1 file' }))

    expect(await screen.findByText('Looks good — tax year 2024 found')).toBeTruthy()
  })

  it('keeps the chosen files after a network error, so retrying is one click', async () => {
    upload.mockRejectedValue(new ApiError(0, "We couldn't reach the server."))
    const { user } = setup()

    await user.upload(screen.getByLabelText('Choose files'), pdf())
    await user.click(screen.getByRole('button', { name: 'Upload and check 1 file' }))

    expect(await screen.findByText("We couldn't reach the server.")).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Upload and check 1 file' })).toBeTruthy()
  })

  it('clears files the server refused, since they would fail again', async () => {
    upload.mockRejectedValue(new ApiError(422, 'This file is not a real PDF.'))
    const { user } = setup()

    await user.upload(screen.getByLabelText('Choose files'), pdf())
    await user.click(screen.getByRole('button', { name: 'Upload and check 1 file' }))

    expect(await screen.findByText('This file is not a real PDF.')).toBeTruthy()
    expect(screen.queryByRole('button', { name: /Upload and check/ })).toBeNull()
  })
})
