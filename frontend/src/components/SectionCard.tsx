import { useEffect, useId, useState } from 'react'
import { ApiError } from '../api'
import { dateTime } from '../format'
import type { Blocker, Section } from '../types'
import { Body } from './Body'
import { Notice } from './Notice'

interface Props {
  section: Section
  blockers: Blocker[]
  canEdit: boolean
  isBusy: boolean
  isFromForm: boolean
  /** Runs an action on this section and refreshes the proposal. */
  act: (path: string, body?: object, method?: 'POST' | 'PATCH') => Promise<void>
  onEditing: (key: string, editing: boolean) => void
}

type Mode = 'view' | 'edit' | 'regenerate' | 'versions'

export function SectionCard(props: Props) {
  const { section, blockers, canEdit, isBusy, isFromForm, act, onEditing } = props
  const [mode, setMode] = useState<Mode>('view')
  const [text, setText] = useState('')
  const [version, setVersion] = useState(section.version)
  const [instruction, setInstruction] = useState('')
  const [error, setError] = useState<unknown>(null)
  const [saving, setSaving] = useState(false)
  const field = useId()
  const isEditing = mode === 'edit'

  useEffect(() => {
    onEditing(section.key, isEditing)
    return () => onEditing(section.key, false)
  }, [isEditing, onEditing, section.key])

  async function run(path: string, body?: object, method?: 'POST' | 'PATCH') {
    setSaving(true)
    setError(null)
    try {
      await act(`/sections/${section.key}/${path}`, body, method)
      setMode('view')
      return true
    } catch (problem) {
      setError(problem)
      return false
    } finally {
      setSaving(false)
    }
  }

  const conflict =
    error instanceof ApiError && typeof error.data.current === 'string' ? error : null

  return (
    <section className={`section ${blockers.length ? 'flagged' : ''}`} id={section.key}>
      <header>
        <h2>{section.title}</h2>
        {canEdit && !isFromForm && mode === 'view' && section.body && (
          <div className="tools">
            <button
              className="link"
              disabled={isBusy}
              onClick={() => {
                setText(section.body)
                setVersion(section.version)
                setError(null)
                setMode('edit')
              }}
            >
              Edit<span className="sr"> {section.title}</span>
            </button>
            <button className="link" disabled={isBusy} onClick={() => setMode('regenerate')}>
              Regenerate<span className="sr"> {section.title}</span>
            </button>
            {section.versions.length > 0 && (
              <button className="link" onClick={() => setMode('versions')}>
                Earlier versions<span className="sr"> of {section.title}</span>
              </button>
            )}
          </div>
        )}
        {canEdit && isFromForm && <span className="muted small">From the form</span>}
      </header>

      {blockers.map((blocker) => (
        <div className="flag" key={blocker.code + (blocker.figure ?? blocker.message)}>
          <p>{blocker.message}</p>
          {canEdit && blocker.code === 'figure' && (
            <button
              className="button small"
              disabled={isBusy || saving}
              onClick={() => run('confirm/', { figure: blocker.figure })}
            >
              I checked it, keep {blocker.figure}
            </button>
          )}
          {canEdit && blocker.code === 'stale' && (
            <button
              className="button small"
              disabled={isBusy || saving}
              onClick={() => run('confirm/')}
            >
              It is still right
            </button>
          )}
        </div>
      ))}

      {error != null && !conflict && <Notice error={error} />}

      {isEditing ? (
        <form
          onSubmit={(event) => {
            event.preventDefault()
            run('', { body: text, version }, 'PATCH')
          }}
        >
          {conflict && (
            <Notice error={conflict}>
              <details>
                <summary>See the latest saved text</summary>
                <Body text={String(conflict.data.current)} />
              </details>
              <div className="row">
                <button
                  type="button"
                  className="button small"
                  onClick={() => {
                    setText(String(conflict.data.current))
                    setVersion(Number(conflict.data.version))
                    setError(null)
                  }}
                >
                  Use the latest text
                </button>
                <button
                  type="button"
                  className="button small"
                  onClick={() => {
                    setVersion(Number(conflict.data.version))
                    setError(null)
                  }}
                >
                  Keep my text, then save
                </button>
              </div>
            </Notice>
          )}
          <label className="sr" htmlFor={field}>
            {section.title} text
          </label>
          <textarea
            id={field}
            autoFocus
            rows={Math.min(18, Math.max(6, text.split('\n').length + 4))}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <p className="muted small">Start a line with “- ” to make a list.</p>
          <div className="row">
            <button className="button primary" disabled={saving || isBusy}>
              Save
            </button>
            <button type="button" className="button" onClick={() => setMode('view')}>
              Cancel
            </button>
          </div>
        </form>
      ) : section.body ? (
        <Body text={section.body} />
      ) : (
        <p className="muted">{isFromForm ? 'Blank in the form.' : 'Not written yet.'}</p>
      )}
      {section.note && section.body && <p className="muted small">{section.note}</p>}

      {mode === 'regenerate' && (
        <form
          className="panel"
          onSubmit={(event) => {
            event.preventDefault()
            run('regenerate/', { instruction }).then((worked) => worked && setInstruction(''))
          }}
        >
          <label htmlFor={field}>What should change?</label>
          <input
            id={field}
            autoFocus
            value={instruction}
            maxLength={2000}
            placeholder="For example: shorter, and mention the training"
            onChange={(event) => setInstruction(event.target.value)}
          />
          <div className="row">
            <button className="button primary" disabled={saving || isBusy}>
              Regenerate this section
            </button>
            <button type="button" className="button" onClick={() => setMode('view')}>
              Cancel
            </button>
          </div>
        </form>
      )}

      {mode === 'versions' && (
        <div className="panel">
          <h3>Earlier versions</h3>
          {section.versions.map((old) => (
            <details key={old.id}>
              <summary>
                Version {old.version}, replaced {dateTime(old.created_at)}
              </summary>
              <Body text={old.body} />
              <button
                className="button small"
                disabled={saving || isBusy}
                onClick={() => run('restore/', { version_id: old.id })}
              >
                Restore this version
              </button>
            </details>
          ))}
          <button className="button" onClick={() => setMode('view')}>
            Close
          </button>
        </div>
      )}

      {canEdit && section.sources.length > 0 && (
        <p className="muted small">Used: {section.sources.join(', ')}</p>
      )}
      {section.confirmed_figures.length > 0 && (
        <p className="confirmed small">
          Added by the salesperson, not in the form: {section.confirmed_figures.join(', ')}
        </p>
      )}
    </section>
  )
}
