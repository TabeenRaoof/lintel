import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, confirmBatch, uploadBatch } from '../../api'
import type { BatchProposal } from '../../types'
import { BatchUpload } from './BatchUpload'

vi.mock('../../api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../api')>()),
  uploadBatch: vi.fn(),
  confirmBatch: vi.fn(),
}))

const upload = vi.mocked(uploadBatch)
const confirm = vi.mocked(confirmBatch)

const PROPOSAL: BatchProposal = {
  batch_id: 7,
  status: 'proposed',
  classifier: 'rules',
  slots: [
    { id: 11, slot: 'A', label: 'Notice of Assessment', required: true, years: [2024] },
    { id: 12, slot: 'B', label: 'Notice of Assessment', required: true, years: [2025] },
    { id: 13, slot: 'P', label: 'Proof of Income Statement', required: false, years: [] },
    { id: 14, slot: 'I', label: 'ID or status document', required: false, years: [] },
  ],
  documents: [
    {
      index: 2,
      label: 'Notice of Assessment, tax year 2024',
      note: null,
      reason: 'matches',
      proposed_slot_id: 11,
      pages: [
        { index: 3, file_name: 'IMG_0003.HEIC', page_in_file: 1 },
        { index: 4, file_name: 'IMG_0004.HEIC', page_in_file: 1 },
      ],
    },
    {
      index: 0,
      label: 'T4 slip',
      note: 'Set to "Don\'t use". If this application asks for it, choose where it goes.',
      reason: 'not_noa',
      proposed_slot_id: null,
      pages: [{ index: 0, file_name: 't4.pdf', page_in_file: 1 }],
    },
    {
      index: 1,
      label: 'Notice of Assessment, tax year 2024',
      note: 'The same pages as IMG_0003.HEIC, so it\'s set to "Don\'t use".',
      reason: 'duplicate',
      proposed_slot_id: null,
      pages: [{ index: 5, file_name: 'IMG_0003 copy.HEIC', page_in_file: 1 }],
    },
    {
      index: 3,
      label: 'Not a Notice of Assessment',
      note: 'We couldn\'t tell what this is, so it\'s set to "Don\'t use". If it\'s your ID or status document, choose that under "Use for".',
      reason: 'unmatched',
      proposed_slot_id: null,
      pages: [{ index: 6, file_name: 'licence.jpg', page_in_file: 1 }],
    },
  ],
}

function photo(name: string) {
  return new File(['heic'], name, { type: 'image/heic' })
}

beforeEach(() => {
  upload.mockReset()
  confirm.mockReset()
})

function setup() {
  const onConfirmed = vi.fn()
  render(<BatchUpload token="tok" onConfirmed={onConfirmed} />)
  return { user: userEvent.setup({ applyAccept: false }), onConfirmed }
}

describe('BatchUpload', () => {
  it('shows the sorted proposal with each suggested slot already chosen', async () => {
    upload.mockResolvedValue(PROPOSAL)
    const { user } = setup()
    const files = [photo('IMG_0003.HEIC'), photo('IMG_0004.HEIC')]

    await user.upload(screen.getByLabelText('Choose all your files'), files)
    await user.click(screen.getByRole('button', { name: 'Sort 2 files' }))

    expect(upload).toHaveBeenCalledWith('tok', files)
    const rows = within(await screen.findByRole('table')).getAllByRole('row').slice(1)
    expect(rows.map((row) => row.querySelector('.batch-label')?.textContent)).toEqual([
      'Notice of Assessment, tax year 2024',
      'T4 slip',
      'Notice of Assessment, tax year 2024',
      'Not a Notice of Assessment',
    ])
    const [noa, copy] = screen.getAllByLabelText('Use Notice of Assessment, tax year 2024 for') as HTMLSelectElement[]
    expect(noa.value).toBe('11')
    expect(copy.value).toBe('')
    expect((screen.getByLabelText('Use T4 slip for') as HTMLSelectElement).value).toBe('')
    expect(screen.getByAltText('IMG_0003.HEIC, page 1').getAttribute('src')).toBe(
      '/api/apply/tok/batch/7/pages/3/thumbnail',
    )
    expect(screen.getByText(/If this application asks for it, choose where it goes/)).toBeTruthy()
    // The optional slots can be chosen too, named for what they hold.
    const options = within(screen.getByLabelText('Use T4 slip for')).getAllByRole('option')
    expect(options.map((option) => option.textContent)).toEqual([
      'Slot A: tax year 2024',
      'Slot B: tax year 2025',
      'Proof of Income Statement',
      'ID or status document',
      "Don't use",
    ])
  })

  it('takes files dragged onto the box, checked like chosen ones', async () => {
    upload.mockResolvedValue(PROPOSAL)
    const { user } = setup()
    const box = screen.getByText('or drag your files here').parentElement as HTMLElement
    const files = [photo('IMG_0003.HEIC'), new File(['x'], 'notes.docx', { type: 'application/msword' })]

    fireEvent.dragEnter(box, { dataTransfer: { types: ['Files'] } })
    expect(box.className).toContain('drop-zone-active')
    expect(screen.getByText('Drop them here')).toBeTruthy()
    fireEvent.drop(box, { dataTransfer: { types: ['Files'], files } })

    expect(box.className).not.toContain('drop-zone-active')
    expect(screen.getByRole('alert').textContent).toMatch(/notes\.docx: only PDF, JPG, PNG and HEIC/)
    expect(within(screen.getByRole('list', { name: 'Files to sort' })).getAllByRole('listitem')).toHaveLength(1)
    await user.click(screen.getByRole('button', { name: 'Sort 1 file' }))
    expect(upload).toHaveBeenCalledWith('tok', [files[0]])
  })

  it('ignores text dragged onto the box', () => {
    setup()
    const box = screen.getByText('or drag your files here').parentElement as HTMLElement
    fireEvent.dragEnter(box, { dataTransfer: { types: ['text/plain'] } })
    expect(box.className).not.toContain('drop-zone-active')
  })

  it('flags a document that fits nothing in the application, and a duplicate, and says what happens to them', async () => {
    upload.mockResolvedValue(PROPOSAL)
    const { user } = setup()

    await user.upload(screen.getByLabelText('Choose all your files'), photo('IMG_0003.HEIC'))
    await user.click(screen.getByRole('button', { name: 'Sort 1 file' }))

    const rows = within(await screen.findByRole('table')).getAllByRole('row').slice(1)
    expect(within(rows[0]).queryByText('Not part of this application')).toBeNull()
    expect(within(rows[1]).getByText('Not part of this application')).toBeTruthy()
    expect(within(rows[2]).getByText('Duplicate')).toBeTruthy()
    expect(within(rows[2]).getByText(/The same pages as IMG_0003.HEIC/)).toBeTruthy()
    // One we can't tell (maybe an ID) is "Not recognised", and the note points to slot I.
    expect(within(rows[3]).getByText('Not recognised')).toBeTruthy()
    expect(within(rows[3]).getByText(/If it's your ID or status document/)).toBeTruthy()
    const deleted = /Anything set to "Don't use" is deleted when you finish/
    expect(screen.getByText(deleted)).toBeTruthy()

    // Once every document goes somewhere, nothing is deleted, so the line goes.
    await user.selectOptions(screen.getByLabelText('Use T4 slip for'), '12')
    const [, copy] = screen.getAllByLabelText('Use Notice of Assessment, tax year 2024 for')
    await user.selectOptions(copy, '11')
    await user.selectOptions(screen.getByLabelText('Use Not a Notice of Assessment for'), '14')
    expect(screen.queryByText(deleted)).toBeNull()
  })

  it("sends the applicant's corrections and reports each slot's result", async () => {
    upload.mockResolvedValue(PROPOSAL)
    confirm.mockResolvedValue({
      results: [
        {
          index: 2,
          documents: [2],
          slot_id: 12,
          slot: 'B',
          slot_name: 'Slot B',
          status: 'warning',
          messages: ['Wrong tax year.'],
          document_id: 9,
        },
        {
          index: 3,
          documents: [3],
          slot_id: 14,
          slot: 'I',
          slot_name: 'ID or status document',
          status: 'ok',
          messages: [],
          document_id: 10,
        },
      ],
    })
    const { user, onConfirmed } = setup()

    await user.upload(screen.getByLabelText('Choose all your files'), photo('IMG_0003.HEIC'))
    await user.click(screen.getByRole('button', { name: 'Sort 1 file' }))
    const [noa] = await screen.findAllByLabelText('Use Notice of Assessment, tax year 2024 for')
    await user.selectOptions(noa, '12')
    await user.selectOptions(screen.getByLabelText('Use Not a Notice of Assessment for'), '14')
    await user.click(screen.getByRole('button', { name: 'Add 2 documents' }))

    expect(confirm).toHaveBeenCalledWith('tok', 7, [
      { document: 2, slot_id: 12 },
      { document: 0, slot_id: null },
      { document: 1, slot_id: null },
      { document: 3, slot_id: 14 },
    ])
    expect(await screen.findByText('Wrong tax year.')).toBeTruthy()
    expect(screen.getByText('ID or status document:')).toBeTruthy()
    expect(onConfirmed).toHaveBeenCalledOnce()
    expect(screen.queryByRole('table')).toBeNull()
  })

  it("shows the server's message when sorting isn't possible", async () => {
    upload.mockRejectedValue(new ApiError(503, "We couldn't sort your pages right now. Please upload to each slot instead."))
    const { user } = setup()

    await user.upload(screen.getByLabelText('Choose all your files'), photo('IMG_0001.HEIC'))
    await user.click(screen.getByRole('button', { name: 'Sort 1 file' }))

    expect(await screen.findByText(/upload to each slot instead/)).toBeTruthy()
  })
})
