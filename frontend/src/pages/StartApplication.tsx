import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError, createApplication, listAgencies } from '../api'
import { Alert } from '../components/Alert'
import { Spinner } from '../components/Spinner'
import { usePageTitle } from '../components/usePageTitle'
import { todayIso } from '../format'
import type { Agency } from '../types'

const MAX_MEMBERS = 12 // the backend accepts 1 to 12 household members

/** One household member row in the form. `key` only identifies the row for React. */
interface MemberRow {
  key: number
  fullName: string
  dateOfBirth: string
  student: boolean
}

let nextKey = 1
function emptyMember(): MemberRow {
  return { key: nextKey++, fullName: '', dateOfBirth: '', student: false }
}

/** Field id -> error message. The ids match the inputs so the summary can link to them. */
type FieldErrors = Record<string, string>

function validate(agencyId: string, contactName: string, members: MemberRow[]): FieldErrors {
  const errors: FieldErrors = {}
  const today = todayIso()
  if (!agencyId) {
    errors['agency'] = 'Choose the housing agency you are applying to.'
  }
  if (!contactName.trim()) {
    errors['contact-name'] = 'Enter a contact name.'
  }
  members.forEach((member, index) => {
    const who = `person ${index + 1}`
    if (!member.fullName.trim()) {
      errors[`member-${member.key}-name`] = `Enter the full name of ${who}.`
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(member.dateOfBirth)) {
      errors[`member-${member.key}-dob`] = `Enter the date of birth of ${who}.`
    } else if (member.dateOfBirth > today) {
      // ISO dates compare correctly as strings.
      errors[`member-${member.key}-dob`] = `The date of birth of ${who} can't be in the future.`
    } else if (member.dateOfBirth < '1900-01-01') {
      errors[`member-${member.key}-dob`] = `Check the year in the date of birth of ${who}.`
    }
  })
  return errors
}

/** Applicant step 1: create an application with the household's details. */
export function StartApplication() {
  usePageTitle('Start an application')
  const navigate = useNavigate()

  const [agencies, setAgencies] = useState<Agency[] | null>(null)
  const [loadError, setLoadError] = useState('')
  const [agencyId, setAgencyId] = useState('')
  const [contactName, setContactName] = useState('')
  const [members, setMembers] = useState<MemberRow[]>(() => [emptyMember()])
  const [errors, setErrors] = useState<FieldErrors>({})
  const [submitError, setSubmitError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const summaryRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    listAgencies()
      .then(setAgencies)
      .catch((error: unknown) => {
        setLoadError(error instanceof ApiError ? error.message : 'Could not load the agencies.')
      })
  }, [])

  function updateMember(key: number, changes: Partial<MemberRow>) {
    setMembers((rows) => rows.map((row) => (row.key === key ? { ...row, ...changes } : row)))
  }

  function removeMember(key: number) {
    setMembers((rows) => rows.filter((row) => row.key !== key))
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setSubmitError('')
    const found = validate(agencyId, contactName, members)
    setErrors(found)
    if (Object.keys(found).length > 0) {
      // Move focus to the list of problems so keyboard and screen-reader users hear it.
      requestAnimationFrame(() => summaryRef.current?.focus())
      return
    }

    setSubmitting(true)
    try {
      const created = await createApplication({
        agency_id: Number(agencyId),
        contact_name: contactName.trim(),
        members: members.map((member) => ({
          full_name: member.fullName.trim(),
          date_of_birth: member.dateOfBirth,
          full_time_student: member.student,
        })),
      })
      // `justCreated` tells the dashboard to show the "save this link" message prominently.
      navigate(`/apply/${created.token}`, { state: { justCreated: true } })
    } catch (error) {
      setSubmitError(error instanceof ApiError ? error.message : 'Something went wrong.')
      setSubmitting(false)
    }
  }

  const errorList = Object.entries(errors)

  return (
    <div className="narrow">
      <h1>Start an application</h1>
      <p className="lead">
        Tell us who you are applying with. Next, you'll upload tax documents for the adults in your
        household.
      </p>

      {errorList.length > 0 && (
        <div className="error-summary" ref={summaryRef} tabIndex={-1} role="alert">
          <p className="alert-title">Please fix the following:</p>
          <ul>
            {errorList.map(([fieldId, message]) => (
              <li key={fieldId}>
                <a href={`#${fieldId}`}>{message}</a>
              </li>
            ))}
          </ul>
        </div>
      )}

      {submitError && (
        <Alert tone="danger" title="We couldn't create your application">
          <p>{submitError}</p>
        </Alert>
      )}

      <form onSubmit={handleSubmit} noValidate>
        <div className={`field ${errors['agency'] ? 'field-error' : ''}`}>
          <label htmlFor="agency">Housing agency</label>
          {loadError && <p className="error-text">{loadError}</p>}
          {errors['agency'] && <p className="error-text">{errors['agency']}</p>}
          <select
            id="agency"
            value={agencyId}
            onChange={(event) => setAgencyId(event.target.value)}
            disabled={!agencies}
            aria-invalid={Boolean(errors['agency'])}
          >
            <option value="">{agencies ? 'Choose an agency' : 'Loading…'}</option>
            {agencies?.map((agency) => (
              <option key={agency.id} value={agency.id}>
                {agency.name} ({agency.province})
              </option>
            ))}
          </select>
        </div>

        <div className={`field ${errors['contact-name'] ? 'field-error' : ''}`}>
          <label htmlFor="contact-name">Contact name</label>
          <p className="hint" id="contact-name-hint">
            The person the agency should contact about this application.
          </p>
          {errors['contact-name'] && <p className="error-text">{errors['contact-name']}</p>}
          <input
            id="contact-name"
            type="text"
            autoComplete="name"
            value={contactName}
            onChange={(event) => setContactName(event.target.value)}
            aria-describedby="contact-name-hint"
            aria-invalid={Boolean(errors['contact-name'])}
            maxLength={200}
          />
        </div>

        <fieldset className="members">
          <legend>Household members</legend>
          <p className="hint">
            Include everyone who will live in the home, including yourself and any children. Each
            person 18 or older who isn't a full-time student will need to upload two Notices of
            Assessment.
          </p>

          {members.map((member, index) => {
            const nameId = `member-${member.key}-name`
            const dobId = `member-${member.key}-dob`
            const studentId = `member-${member.key}-student`
            return (
              <div className="member-row" key={member.key}>
                <div className="member-row-header">
                  <h3>Person {index + 1}</h3>
                  {members.length > 1 && (
                    <button
                      type="button"
                      className="button button-link"
                      onClick={() => removeMember(member.key)}
                    >
                      Remove<span className="visually-hidden"> person {index + 1}</span>
                    </button>
                  )}
                </div>

                <div className={`field ${errors[nameId] ? 'field-error' : ''}`}>
                  <label htmlFor={nameId}>Full name</label>
                  {errors[nameId] && <p className="error-text">{errors[nameId]}</p>}
                  <input
                    id={nameId}
                    type="text"
                    value={member.fullName}
                    onChange={(event) => updateMember(member.key, { fullName: event.target.value })}
                    aria-invalid={Boolean(errors[nameId])}
                    maxLength={200}
                  />
                </div>

                <div className={`field ${errors[dobId] ? 'field-error' : ''}`}>
                  <label htmlFor={dobId}>Date of birth</label>
                  {errors[dobId] && <p className="error-text">{errors[dobId]}</p>}
                  <input
                    id={dobId}
                    type="date"
                    className="input-date"
                    value={member.dateOfBirth}
                    max={todayIso()}
                    onChange={(event) =>
                      updateMember(member.key, { dateOfBirth: event.target.value })
                    }
                    aria-invalid={Boolean(errors[dobId])}
                  />
                </div>

                <div className="checkbox">
                  <input
                    id={studentId}
                    type="checkbox"
                    checked={member.student}
                    onChange={(event) => updateMember(member.key, { student: event.target.checked })}
                  />
                  <label htmlFor={studentId}>Full-time student</label>
                </div>
              </div>
            )
          })}

          <button
            type="button"
            className="button button-secondary"
            onClick={() => setMembers((rows) => [...rows, emptyMember()])}
            disabled={members.length >= MAX_MEMBERS}
          >
            Add another person
          </button>
          {members.length >= MAX_MEMBERS && (
            <p className="hint">You can add up to {MAX_MEMBERS} people.</p>
          )}
        </fieldset>

        <p className="hint">
          Your application date is set automatically when you continue. It stays the same even if
          you replace documents later.
        </p>

        {submitting ? (
          <Spinner label="Creating your application…" />
        ) : (
          <button type="submit" className="button button-primary button-large">
            Create application
          </button>
        )}
      </form>
    </div>
  )
}
