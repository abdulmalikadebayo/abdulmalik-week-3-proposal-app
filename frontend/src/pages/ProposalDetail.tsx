import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError, request } from '../api'
import { useAuth } from '../auth'
import { DecisionNotes } from '../components/DecisionNotes'
import { Dialog } from '../components/Dialog'
import { Materials } from '../components/Materials'
import { Notice } from '../components/Notice'
import { SectionCard } from '../components/SectionCard'
import { Status } from '../components/Status'
import { dateTime, longDate } from '../format'
import type { Action, Proposal } from '../types'
import { useLeaveWarning } from '../useLeaveWarning'

const FROM_FORM = ['timeline', 'pricing']
// What the manager compares the draft with. Timeline and pricing are in the draft itself.
const FORM_ANSWERS = [
  ['client_needs_summary', "Client's needs"],
  ['project_scope', 'Project scope'],
  ['goals_and_objectives', 'Goals and objectives'],
  ['recommended_services', 'Recommended services'],
] as const

export function ProposalDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const isManager = useAuth().profile?.role === 'manager'
  const path = `/proposals/${id}`
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [dialog, setDialog] = useState<'send' | 'return' | 'redraft' | null>(null)
  const [comment, setComment] = useState('')
  const [editing, setEditing] = useState<string[]>([])

  // Answers for a proposal the user has already left are ignored.
  const currentPath = useRef(path)
  useEffect(() => {
    currentPath.current = path
  }, [path])
  const [loadError, setLoadError] = useState<unknown>(null)
  const load = useCallback(async () => {
    try {
      const next = await request<Proposal>(`${path}/`)
      if (currentPath.current !== path) return
      setProposal(next)
      setLoadError(null)
    } catch (problem) {
      if (currentPath.current === path) setLoadError(problem)
    }
  }, [path])
  useEffect(() => {
    setProposal(null)
    setError(null)
    load()
  }, [load])

  const isDrafting = proposal?.is_drafting ?? false
  const isSending = proposal?.status === 'sending'
  useEffect(() => {
    if (!isDrafting && !isSending) return
    const timer = setInterval(load, 2000)
    return () => clearInterval(timer)
  }, [isDrafting, isSending, load])
  useLeaveWarning(editing.length > 0)

  const onEditing = useCallback((key: string, isOpen: boolean) => {
    setEditing((keys) => {
      if (isOpen === keys.includes(key)) return keys
      return isOpen ? [...keys, key] : keys.filter((k) => k !== key)
    })
  }, [])

  const actOnSection = useCallback(
    async (suffix: string, body: object = {}, method: 'POST' | 'PATCH' = 'POST') => {
      setProposal(await request<Proposal>(`${path}${suffix}`, { method, body }))
    },
    [path],
  )

  async function act(suffix: string, body: object = {}) {
    setBusy(true)
    setError(null)
    setDialog(null)
    try {
      const next = await request<Proposal>(`${path}/${suffix}/`, { body })
      if (next.id === proposal?.id) setProposal(next)
      else navigate(`/proposals/${next.id}`)
      return true
    } catch (problem) {
      setError(problem)
      // The status may have changed, for example to "Send failed".
      await load()
      return false
    } finally {
      setBusy(false)
    }
  }

  if (!proposal) {
    return (
      <main className="page">
        {loadError ? <Notice error={loadError} /> : <p className="muted">Loading…</p>}
      </main>
    )
  }

  const can = (action: Action) => proposal.actions.includes(action)
  const canEdit = can('edit')
  const isDrafted = proposal.sections.some((s) => s.body && !FROM_FORM.includes(s.key))
  const general = proposal.blockers.filter((b) => !b.section && b.code !== 'job_running')
  // A refused file is explained beside the upload, and there is nothing left to fix.
  const latest = proposal.events.find((event) => event.kind !== 'material_failed')
  const isShown = error instanceof ApiError && error.reference === latest?.reference
  const locked = busy || isDrafting

  return (
    <main className="page">
      <Link to="/">{isManager ? 'All approvals' : 'All proposals'}</Link>
      <div className="split page-title">
        <div>
          <h1 className="wrap">{proposal.company_name}</h1>
          <p className="muted">
            For {proposal.client_name} ({proposal.client_email})
            {proposal.date_of_call && `, call on ${longDate(proposal.date_of_call)}`}
          </p>
        </div>
        <Status value={proposal.status} />
      </div>

      {(error ?? loadError) != null && <Notice error={error ?? loadError} />}
      {latest?.reference && !isShown && (
        <Notice reference={latest.reference}>
          <p>{latest.message}</p>
        </Notice>
      )}
      {proposal.possible_duplicate && canEdit && (
        <Notice tone="warning">
          <p>
            There is already{' '}
            <Link to={`/proposals/${proposal.possible_duplicate}`}>a proposal for this call</Link>.
          </p>
        </Notice>
      )}
      {proposal.revised_by && (
        <Notice tone="info">
          <p>
            {proposal.is_replaced
              ? 'A newer version was sent, so the client can no longer open this one. '
              : 'A revision has been started. The client sees this version until it is sent. '}
            <Link to={`/proposals/${proposal.revised_by}`}>Open the revision</Link>
          </p>
        </Notice>
      )}
      {isSending && (
        <Notice tone="info">
          <p>Sending now. This page updates by itself.</p>
        </Notice>
      )}
      {isDrafting && (
        <Notice tone="info">
          <p>Claude is working. This usually takes under a minute. You can leave this page.</p>
        </Notice>
      )}

      {can('decide') && (
        <section className="decision">
          <h2>Your decision</h2>
          <p>
            {proposal.salesperson_name} asked for approval. Read the proposal below. It cannot go to
            the client until you approve it.
          </p>
          <DecisionNotes proposal={proposal} />
          <div className="row">
            <button
              className="button primary"
              disabled={busy}
              onClick={() =>
                act('decision', { decision: 'approve', revision: proposal.revision })
              }
            >
              Approve
            </button>
            <button className="button" disabled={busy} onClick={() => setDialog('return')}>
              Return with comments
            </button>
          </div>
        </section>
      )}
      {isManager && proposal.status === 'draft' && !canEdit && (
        <Notice tone="info">
          <p>The salesperson is still working on this. You can decide once it is submitted.</p>
        </Notice>
      )}

      <div className="actions">
        {canEdit && (
          <>
            <button
              className={`button ${isDrafted ? '' : 'primary'}`}
              disabled={locked || editing.length > 0}
              onClick={() => (isDrafted ? setDialog('redraft') : act('generate'))}
            >
              {isDrafted ? 'Redraft everything' : 'Draft with Claude'}
            </button>
            <Link className="button" to={`${path}/edit`}>
              Edit the form
            </Link>
          </>
        )}
        {can('submit') && isDrafted && (
          <button
            className="button primary"
            disabled={locked || proposal.blockers.length > 0 || editing.length > 0}
            onClick={() => act('submit')}
          >
            Submit for approval
          </button>
        )}
        {can('send') && (
          <button className="button primary" disabled={busy} onClick={() => setDialog('send')}>
            {proposal.status === 'send_failed' ? 'Try sending again' : 'Send to client'}
          </button>
        )}
        {can('resolve_send') && (
          <>
            <button
              className="button"
              disabled={busy}
              onClick={() => act('resolve-send', { was_sent: true })}
            >
              It was sent
            </button>
            <button
              className="button"
              disabled={busy}
              onClick={() => act('resolve-send', { was_sent: false })}
            >
              It was not sent
            </button>
          </>
        )}
        {can('notify') && (
          <button className="button" disabled={busy} onClick={() => act('notify')}>
            Email the manager again
          </button>
        )}
        {can('withdraw') && (
          <button className="button" disabled={busy} onClick={() => act('withdraw')}>
            Withdraw to edit
          </button>
        )}
        {can('revise') && (
          <button className="button" disabled={busy} onClick={() => act('revise')}>
            Create revision
          </button>
        )}
        {proposal.client_link && (
          <a className="button" href={proposal.client_link} target="_blank" rel="noreferrer">
            Open client page
          </a>
        )}
      </div>

      <div className="columns">
        <article className="document">
          {proposal.sections.map((section) => (
            <SectionCard
              key={section.key}
              section={section}
              blockers={
                isDrafted || FROM_FORM.includes(section.key)
                  ? proposal.blockers.filter((b) => b.section === section.key)
                  : []
              }
              canEdit={canEdit}
              isBusy={locked}
              isFromForm={FROM_FORM.includes(section.key)}
              act={actOnSection}
              onEditing={onEditing}
            />
          ))}
        </article>

        <aside>
          {can('submit') && isDrafted && (
            <section className="rail-block">
              <h2>Before you submit</h2>
              {proposal.blockers.length === 0 && editing.length === 0 && (
                <p className="ready">Ready to submit.</p>
              )}
              {editing.length > 0 && <p>Save or cancel your open edits.</p>}
              <ul className="plain">
                {proposal.blockers
                  .filter((b) => b.section)
                  .map((blocker, index) => (
                    <li key={index}>
                      <a href={`#${blocker.section}`}>{blocker.message}</a>
                    </li>
                  ))}
                {general.map((blocker, index) => (
                  <li key={`general-${index}`}>
                    {blocker.message}
                    {blocker.code === 'unchecked' && (
                      <span className="row">
                        <button
                          className="button small"
                          disabled={locked}
                          onClick={() => act('check')}
                        >
                          Check again
                        </button>
                      </span>
                    )}
                    {(blocker.code === 'conflict' || blocker.code === 'concern') && (
                      <span className="row">
                        <button
                          className="button small"
                          disabled={locked}
                          onClick={() => act(`conflicts/${blocker.index}/resolve`)}
                        >
                          {blocker.code === 'concern' ? 'Accept it' : "Keep the form's version"}
                        </button>
                        <Link className="button small" to={`${path}/edit`}>
                          Edit the form
                        </Link>
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}
          {canEdit && proposal.questions.length > 0 && (
            <section className="rail-block">
              <h2>Questions from Claude</h2>
              <ul>
                {proposal.questions.map((question) => (
                  <li key={question}>{question}</li>
                ))}
              </ul>
            </section>
          )}
          {isManager && (
            <section className="rail-block">
              <h2>What the salesperson entered</h2>
              {FORM_ANSWERS.map(([key, label]) => (
                <details key={key} open={can('decide')}>
                  <summary>{label}</summary>
                  <p className="wrap answer">{proposal[key] || 'Left blank.'}</p>
                </details>
              ))}
            </section>
          )}
          <Materials
            proposal={proposal}
            canEdit={canEdit && !isDrafting}
            onChange={setProposal}
          />
          {can('link') && (
            <section className="rail-block">
              <h2>Client link</h2>
              <p>{proposal.link_enabled ? 'The link works.' : 'The link is switched off.'}</p>
              <button
                className="button small"
                disabled={busy}
                onClick={() => act('link', { enabled: !proposal.link_enabled })}
              >
                {proposal.link_enabled ? 'Switch off' : 'Switch on'}
              </button>
            </section>
          )}
          <section className="rail-block">
            <h2>History</h2>
            <ol className="history">
              {proposal.events.map((event) => (
                <li key={event.id} className={event.reference ? 'failed' : ''}>
                  <p className="wrap">{event.message}</p>
                  <p className="muted small wrap">
                    {dateTime(event.created_at)}
                    {event.actor && `, ${event.actor}`}
                    {event.reference && `, reference ${event.reference}`}
                  </p>
                </li>
              ))}
            </ol>
          </section>
          {can('test_failure') && (
            <details className="rail-block">
              <summary>Demo tool: test failure handling</summary>
              <p className="muted small">
                Makes the next step fail once, to check that failures are visible. It never skips
                approval.
              </p>
              {proposal.test_failure && <p>Next {proposal.test_failure} step will fail.</p>}
              <div className="row">
                {['generation', 'pdf', 'email'].map((step) => (
                  <button
                    key={step}
                    className="button small"
                    disabled={busy}
                    onClick={() => act('test-failure', { step })}
                  >
                    Fail next {step}
                  </button>
                ))}
              </div>
            </details>
          )}
        </aside>
      </div>

      {dialog === 'redraft' && (
        <Dialog title="Rewrite every section?" onClose={() => setDialog(null)}>
          <p>Your current text moves to earlier versions, so you can restore it.</p>
          <div className="row">
            <button className="button primary" onClick={() => act('generate')}>
              Redraft everything
            </button>
            <button className="button" onClick={() => setDialog(null)}>
              Cancel
            </button>
          </div>
        </Dialog>
      )}
      {dialog === 'send' && (
        <Dialog title="Send this proposal?" onClose={() => setDialog(null)}>
          <p>It goes to {proposal.client_name} at:</p>
          <p className="address wrap">{proposal.client_email}</p>
          <p className="muted">Check the address. A sent email cannot be taken back.</p>
          <div className="row">
            <button className="button primary" onClick={() => act('send')}>
              Send to this address
            </button>
            <button className="button" onClick={() => setDialog(null)}>
              Cancel
            </button>
          </div>
        </Dialog>
      )}
      {dialog === 'return' && (
        <Dialog title="What needs to change?" onClose={() => setDialog(null)}>
          <form
            onSubmit={(event) => {
              event.preventDefault()
              act('decision', {
                decision: 'return',
                revision: proposal.revision,
                comment,
              }).then((worked) => worked && setComment(''))
            }}
          >
            <label className="sr" htmlFor="comment">
              Comments
            </label>
            <textarea
              id="comment"
              rows={5}
              required
              value={comment}
              onChange={(event) => setComment(event.target.value)}
            />
            <div className="row">
              <button className="button primary" disabled={!comment.trim()}>
                Return to salesperson
              </button>
              <button type="button" className="button" onClick={() => setDialog(null)}>
                Cancel
              </button>
            </div>
          </form>
        </Dialog>
      )}
    </main>
  )
}
