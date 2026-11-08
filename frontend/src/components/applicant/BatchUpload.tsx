import { useId, useState, type ChangeEvent } from 'react'
import { ApiError, batchThumbnailUrl, confirmBatch, uploadBatch } from '../../api'
import { applicantYearsText, plural } from '../../format'
import type { BatchProposal, BatchReason, BatchResult, BatchSlot } from '../../types'
import { Alert } from '../Alert'
import { Spinner } from '../Spinner'
import { ACCEPT, TYPES_TEXT, addFiles, sizeText } from './fileRules'

const MAX_FILES = 20 // the backend's max_files_per_batch
const DONT_USE = ''

// Rows flagged in the table, left out ("Don't use") unless the applicant chooses a slot.
const FLAGS: Partial<Record<BatchReason, string>> = {
  not_noa: 'Not part of this application', // chosen by mistake: an invoice, an ID...
  duplicate: 'Duplicate', // the same pages as another file in the batch
}

function slotText(slot: BatchSlot): string {
  return `Slot ${slot.slot}: tax year ${applicantYearsText(slot.years)}`
}

interface BatchUploadProps {
  token: string
  onConfirmed: () => void // reload the dashboard, so the slot cards show what was added
}

/**
 * "Upload everything at once" (decision 62), offered when one adult needs NOAs.
 *
 *  1. The applicant chooses all their files: PDFs, photos, even documents we don't need.
 *  2. The server reads each page, groups the pages into documents and suggests a slot for each.
 *  3. The applicant checks the table (sorted by slot), changes any "Use for" choice, confirms.
 *  4. Each document they put in a slot is uploaded and checked exactly like a single upload; the
 *     results show here and in the slot cards below.
 */
export function BatchUpload({ token, onConfirmed }: BatchUploadProps) {
  const inputId = useId()
  const hintId = useId()

  const [selected, setSelected] = useState<File[]>([])
  const [fileError, setFileError] = useState('')
  const [busy, setBusy] = useState<'' | 'sorting' | 'confirming'>('')
  const [error, setError] = useState('')
  const [proposal, setProposal] = useState<BatchProposal | null>(null)
  const [choices, setChoices] = useState<Record<number, string>>({})
  const [results, setResults] = useState<BatchResult[] | null>(null)

  function handleFilesChosen(event: ChangeEvent<HTMLInputElement>) {
    const chosen = Array.from(event.target.files ?? [])
    event.target.value = ''
    if (chosen.length === 0) return
    const [merged, problems] = addFiles(selected, chosen, MAX_FILES)
    setSelected(merged)
    setFileError(problems)
    setResults(null)
  }

  async function handleSort() {
    setBusy('sorting')
    setError('')
    try {
      const sorted = await uploadBatch(token, selected)
      setProposal(sorted)
      setChoices(
        Object.fromEntries(
          sorted.documents.map((doc) => [doc.index, doc.proposed_slot_id === null ? DONT_USE : String(doc.proposed_slot_id)]),
        ),
      )
      setSelected([])
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'The upload failed. Please try again.')
    } finally {
      setBusy('')
    }
  }

  async function handleConfirm() {
    if (!proposal) return
    setBusy('confirming')
    setError('')
    try {
      const assignments = proposal.documents.map((doc) => ({
        document: doc.index,
        slot_id: choices[doc.index] === DONT_USE ? null : Number(choices[doc.index]),
      }))
      const outcome = await confirmBatch(token, proposal.batch_id, assignments)
      setResults(outcome.results)
      setProposal(null)
      onConfirmed()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Something went wrong. Please try again.')
    } finally {
      setBusy('')
    }
  }

  function startOver() {
    setProposal(null)
    setChoices({})
    setError('')
  }

  const chosenCount = proposal ? Object.values(choices).filter((value) => value !== DONT_USE).length : 0
  const leftOutCount = proposal ? proposal.documents.length - chosenCount : 0

  return (
    <section className="batch-section" aria-labelledby="batch-heading">
      <h2 id="batch-heading">Upload everything at once</h2>
      <p>
        Have several documents? Choose them all here, in any order. We'll sort the pages into documents and suggest
        where each one goes. You check the list before anything is added. You can still upload to each slot below.
      </p>

      {error && (
        <Alert tone="danger">
          <p>{error}</p>
        </Alert>
      )}

      {results && (
        <Alert tone={results.some((r) => r.status !== 'ok') ? 'warning' : 'success'} title="Added to your application">
          {results.length === 0 ? (
            <p>Nothing was added: you chose not to use any of the documents.</p>
          ) : (
            <ul className="message-list">
              {results.map((result) => (
                <li key={result.index}>
                  <strong>Slot {result.slot}:</strong>{' '}
                  {result.status === 'ok'
                    ? 'received.'
                    : result.status === 'blocked'
                      ? `not accepted. ${result.messages.join(' ')}`
                      : result.messages.join(' ')}
                </li>
              ))}
            </ul>
          )}
        </Alert>
      )}

      {busy === 'sorting' && <Spinner label="Reading and sorting your pages…" />}
      {busy === 'confirming' && <Spinner label="Adding and checking your documents…" />}

      {!proposal && !busy && (
        <div className="upload">
          <input
            id={inputId}
            className="file-input"
            type="file"
            multiple
            accept={ACCEPT}
            onChange={handleFilesChosen}
            aria-describedby={hintId}
          />
          <label htmlFor={inputId} className="button button-secondary file-label">
            {selected.length ? 'Add more files' : 'Choose all your files'}
          </label>
          <p className="hint" id={hintId}>
            {TYPES_TEXT}, up to {MAX_FILES} files, each under 15 MB. Phone photos: one photo per page.
          </p>
          {fileError && (
            <p className="error-text" role="alert">
              {fileError}
            </p>
          )}
          {selected.length > 0 && (
            <>
              <ul className="file-list" aria-label="Files to sort">
                {selected.map((file, index) => (
                  <li key={`${file.name}-${file.size}-${file.lastModified}`}>
                    <span className="file-name">{file.name}</span>
                    <span className="muted"> {sizeText(file.size)}</span>
                    <button
                      type="button"
                      className="button button-link"
                      onClick={() => setSelected((current) => current.filter((_, i) => i !== index))}
                    >
                      Remove<span className="visually-hidden"> {file.name}</span>
                    </button>
                  </li>
                ))}
              </ul>
              <button type="button" className="button button-primary" onClick={handleSort}>
                Sort {plural(selected.length, 'file')}
              </button>
            </>
          )}
        </div>
      )}

      {proposal && !busy && (
        <>
          <h3>Check where each document goes</h3>
          <p className="hint">
            We found {plural(proposal.documents.length, 'document')}. Change "Use for" if anything is wrong, then add
            them. Each one is checked when it's added.
          </p>
          <div className="table-wrap">
            <table className="table batch-table">
              <thead>
                <tr>
                  <th scope="col">Pages</th>
                  <th scope="col">What we found</th>
                  <th scope="col">Use for</th>
                </tr>
              </thead>
              <tbody>
                {proposal.documents.map((doc) => {
                  const selectId = `${inputId}-use-${doc.index}`
                  return (
                    <tr key={doc.index}>
                      <td>
                        <div className="batch-thumbs">
                          {doc.pages.map((page) => (
                            <img
                              key={page.index}
                              src={batchThumbnailUrl(token, proposal.batch_id, page.index)}
                              alt={`${page.file_name}, page ${page.page_in_file}`}
                              loading="lazy"
                            />
                          ))}
                        </div>
                        <p className="muted batch-files">
                          {[...new Set(doc.pages.map((page) => page.file_name))].join(', ')} ({plural(doc.pages.length, 'page')})
                        </p>
                      </td>
                      <td>
                        <p className="batch-label">{doc.label}</p>
                        {FLAGS[doc.reason] && (
                          <p className="batch-flag">
                            <span className="badge badge-warning">{FLAGS[doc.reason]}</span>
                          </p>
                        )}
                        {doc.note && <p className="hint">{doc.note}</p>}
                      </td>
                      <td>
                        <label className="visually-hidden" htmlFor={selectId}>
                          Use {doc.label} for
                        </label>
                        <select
                          id={selectId}
                          value={choices[doc.index] ?? DONT_USE}
                          onChange={(event) => setChoices((current) => ({ ...current, [doc.index]: event.target.value }))}
                        >
                          {proposal.slots.map((slot) => (
                            <option key={slot.id} value={String(slot.id)}>
                              {slotText(slot)}
                            </option>
                          ))}
                          <option value={DONT_USE}>Don't use</option>
                        </select>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          {leftOutCount > 0 && (
            <p className="hint">Anything set to "Don't use" is deleted when you finish. We don't keep a copy.</p>
          )}
          <div className="button-row">
            <button type="button" className="button button-primary" onClick={handleConfirm}>
              {chosenCount ? `Add ${plural(chosenCount, 'document')}` : 'Finish without adding'}
            </button>
            <button type="button" className="button button-secondary" onClick={startOver}>
              Start over
            </button>
          </div>
        </>
      )}
    </section>
  )
}
