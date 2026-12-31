import { useRef, useState } from 'react'
import { request } from '../api'
import type { Proposal } from '../types'
import { Notice } from './Notice'

interface Props {
  proposal: Proposal
  canEdit: boolean
  onChange: (proposal: Proposal) => void
}

export function Materials({ proposal, canEdit, onChange }: Props) {
  const [text, setText] = useState('')
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const file = useRef<HTMLInputElement>(null)
  const path = `/proposals/${proposal.id}/materials/`

  async function run(action: () => Promise<Proposal>) {
    setBusy(true)
    setError(null)
    try {
      onChange(await action())
      return true
    } catch (problem) {
      setError(problem)
      return false
    } finally {
      setBusy(false)
    }
  }

  function upload(chosen: File | undefined) {
    if (!chosen) return
    const form = new FormData()
    form.append('file', chosen)
    run(() => request<Proposal>(path, { body: form })).finally(() => {
      if (file.current) file.current.value = ''
    })
  }

  return (
    <section className="rail-block">
      <h2>Supporting material</h2>
      {proposal.materials.length === 0 && <p className="muted">None added.</p>}
      <ul className="plain">
        {proposal.materials.map((material) => (
          <li key={material.id} className="split">
            <span className="wrap">{material.name}</span>
            {canEdit && (
              <button
                className="link"
                disabled={busy}
                onClick={() =>
                  run(() => request<Proposal>(`${path}${material.id}/`, { method: 'DELETE' }))
                }
              >
                Remove<span className="sr"> {material.name}</span>
              </button>
            )}
          </li>
        ))}
      </ul>
      {error != null && <Notice error={error} />}
      {canEdit && (
        <>
          <label htmlFor="material-file">Add a file</label>
          <input
            id="material-file"
            ref={file}
            type="file"
            accept=".pdf,.txt,.md"
            disabled={busy}
            onChange={(event) => upload(event.target.files?.[0])}
          />
          <p className="muted small">PDF, TXT or MD, up to 4 MB.</p>
          <details>
            <summary>Paste notes instead</summary>
            <label className="sr" htmlFor="material-text">
              Notes
            </label>
            <textarea
              id="material-text"
              rows={5}
              value={text}
              onChange={(event) => setText(event.target.value)}
            />
            <button
              className="button small"
              disabled={busy || !text.trim()}
              onClick={async () => {
                if (await run(() => request<Proposal>(path, { body: { text } }))) setText('')
              }}
            >
              Add notes
            </button>
          </details>
        </>
      )}
    </section>
  )
}
