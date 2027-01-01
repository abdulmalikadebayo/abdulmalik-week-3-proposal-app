import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError, request } from '../api'
import { useAuth } from '../auth'
import { Notice } from '../components/Notice'
import type { Intake, Proposal } from '../types'
import { useLeaveWarning } from '../useLeaveWarning'

interface Field {
  key: keyof Intake
  label: string
  type?: 'text' | 'email' | 'date' | 'long'
  required?: boolean
  hint?: string
}

const GROUPS: { title: string; fields: Field[] }[] = [
  {
    title: 'Client',
    fields: [
      { key: 'company_name', label: 'Company name', required: true },
      { key: 'client_name', label: 'Client name', required: true },
      {
        key: 'client_email',
        label: 'Client email',
        type: 'email',
        required: true,
        hint: 'The approved proposal is sent here.',
      },
      { key: 'date_of_call', label: 'Date of call', type: 'date' },
      { key: 'salesperson_name', label: 'Salesperson name', required: true },
    ],
  },
  {
    title: 'What they need',
    fields: [
      {
        key: 'client_needs_summary',
        label: "Summary of client's needs",
        type: 'long',
        required: true,
      },
      { key: 'project_scope', label: 'Project scope', type: 'long' },
      { key: 'goals_and_objectives', label: 'Goals and objectives', type: 'long' },
      {
        key: 'recommended_services',
        label: 'Recommended services or deliverables',
        type: 'long',
      },
    ],
  },
  {
    title: 'Terms',
    fields: [
      {
        key: 'proposed_timeline',
        label: 'Proposed timeline',
        type: 'long',
        hint: 'Shown to the client exactly as you type it.',
      },
      {
        key: 'estimated_pricing',
        label: 'Estimated pricing',
        type: 'long',
        hint: 'Shown to the client exactly as you type it. Include the currency.',
      },
    ],
  },
]
const KEYS = GROUPS.flatMap((group) => group.fields.map((field) => field.key))

export function ProposalForm() {
  const { id } = useParams()
  const { profile } = useAuth()
  const navigate = useNavigate()
  const fullName = `${profile?.user.first_name ?? ''} ${profile?.user.last_name ?? ''}`.trim()
  const [values, setValues] = useState<Record<string, string> | null>(
    id ? null : { salesperson_name: fullName },
  )
  const [version, setVersion] = useState(0)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [isChanged, setIsChanged] = useState(false)
  useLeaveWarning(isChanged && !busy)

  // Returns a cancel function, so a late answer never replaces what was typed.
  const load = useCallback(() => {
    if (!id) return
    let isCurrent = true
    request<Proposal>(`/proposals/${id}/`)
      .then((proposal) => {
        if (!isCurrent) return
        setValues(Object.fromEntries(KEYS.map((key) => [key, proposal[key] ?? ''])))
        setVersion(proposal.version)
        setError(null)
        setIsChanged(false)
      })
      .catch((problem) => isCurrent && setError(problem))
    return () => {
      isCurrent = false
    }
  }, [id])
  useEffect(load, [load])

  async function save() {
    setBusy(true)
    setError(null)
    const body = { ...values, date_of_call: values?.date_of_call || null, version }
    try {
      const saved = await request<Proposal>(id ? `/proposals/${id}/` : '/proposals/', {
        method: id ? 'PATCH' : 'POST',
        body,
      })
      navigate(`/proposals/${saved.id}`)
    } catch (problem) {
      setError(problem)
      setBusy(false)
      window.scrollTo({ top: 0 })
    }
  }

  const problems = (error instanceof ApiError ? error.data.fields : undefined) as
    | Record<string, string[]>
    | undefined

  if (profile?.role === 'manager') {
    return (
      <main className="page narrow">
        <Link to="/">All approvals</Link>
        <Notice tone="warning">
          <p>Only a salesperson can create or edit proposals.</p>
        </Notice>
      </main>
    )
  }

  return (
    <main className="page narrow">
      <Link to={id ? `/proposals/${id}` : '/'}>Back</Link>
      <h1>{id ? 'Edit the form' : 'New proposal'}</h1>
      <p className="muted">
        Blank optional fields are flagged later and must be filled in before approval.
      </p>
      {error != null && (
        <Notice error={error}>
          {error instanceof ApiError && typeof error.data.version === 'number' && (
            <div className="row">
              <button
                className="button small"
                onClick={() => {
                  setVersion(Number(error.data.version))
                  setError(null)
                }}
              >
                Keep my answers, then save
              </button>
              <button className="button small" onClick={load}>
                Use the latest version
              </button>
            </div>
          )}
        </Notice>
      )}
      {!values && !error && <p className="muted">Loading…</p>}
      {values && (
        <form
          noValidate
          onSubmit={(event) => {
            event.preventDefault()
            save()
          }}
        >
          {GROUPS.map((group) => (
            <fieldset key={group.title}>
              <legend>{group.title}</legend>
              {group.fields.map((field) => {
                const problem = problems?.[field.key]?.[0]
                const shared = {
                  id: field.key,
                  value: values[field.key] ?? '',
                  required: field.required,
                  'aria-invalid': problem ? true : undefined,
                  'aria-describedby': `${field.key}-help`,
                  onChange: (event: { target: { value: string } }) => {
                    setIsChanged(true)
                    setValues({ ...values, [field.key]: event.target.value })
                  },
                }
                return (
                  <div className="field" key={field.key}>
                    <label htmlFor={field.key}>
                      {field.label}
                      {!field.required && <span className="muted"> (optional)</span>}
                    </label>
                    {field.type === 'long' ? (
                      <textarea rows={3} {...shared} />
                    ) : (
                      <input type={field.type ?? 'text'} {...shared} />
                    )}
                    <p id={`${field.key}-help`} className={problem ? 'problem' : 'muted small'}>
                      {problem ?? field.hint}
                    </p>
                  </div>
                )
              })}
            </fieldset>
          ))}
          <button className="button primary" disabled={busy}>
            {busy ? 'Saving…' : id ? 'Save changes' : 'Save and continue'}
          </button>
        </form>
      )}
    </main>
  )
}
