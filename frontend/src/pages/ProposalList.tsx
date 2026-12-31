import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { download, request } from '../api'
import { useAuth } from '../auth'
import { Notice } from '../components/Notice'
import { Status } from '../components/Status'
import { dateTime } from '../format'
import type { ProposalSummary, Status as StatusName } from '../types'

const FILTERS: { label: string; statuses: StatusName[] }[] = [
  { label: 'All', statuses: [] },
  { label: 'Draft', statuses: ['draft'] },
  { label: 'In review', statuses: ['in_review'] },
  { label: 'Approved', statuses: ['approved', 'sending'] },
  { label: 'Sent', statuses: ['sent'] },
  { label: 'Send problems', statuses: ['send_failed', 'send_unconfirmed'] },
]

export function ProposalList() {
  const { profile } = useAuth()
  const [proposals, setProposals] = useState<ProposalSummary[] | null>(null)
  const [filter, setFilter] = useState(profile?.role === 'manager' ? 2 : 0)
  const [error, setError] = useState<unknown>(null)

  useEffect(() => {
    request<ProposalSummary[]>('/proposals/').then(setProposals).catch(setError)
  }, [])

  const matching = (index: number) => {
    const { statuses } = FILTERS[index]
    return (proposals ?? []).filter((p) => !statuses.length || statuses.includes(p.status))
  }
  const shown = matching(filter)

  return (
    <main className="page">
      <div className="split page-title">
        <h1>Proposals</h1>
        <div className="row">
          <button
            className="button"
            onClick={() => download('/proposals/export/', 'proposals.csv').catch(setError)}
          >
            Export CSV
          </button>
          <Link className="button primary" to="/proposals/new">
            New proposal
          </Link>
        </div>
      </div>
      {error != null && <Notice error={error} />}
      <div className="filters" role="group" aria-label="Filter by status">
        {FILTERS.map(({ label }, index) => (
          <button
            key={label}
            className="filter"
            aria-pressed={index === filter}
            onClick={() => setFilter(index)}
          >
            {label} {proposals && <span className="count">{matching(index).length}</span>}
          </button>
        ))}
      </div>
      {!proposals && !error && <p className="muted">Loading…</p>}
      {proposals && shown.length === 0 && (
        <p className="empty">
          {proposals.length ? 'No proposals here.' : 'No proposals yet. Create the first one.'}
        </p>
      )}
      {shown.length > 0 && (
        <table className="log">
          <thead>
            <tr>
              <th scope="col">Company</th>
              <th scope="col">Status</th>
              <th scope="col">Salesperson</th>
              <th scope="col">Approved by</th>
              <th scope="col">Updated</th>
              <th scope="col">Sent</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((p) => (
              <tr key={p.id}>
                <td>
                  <Link to={`/proposals/${p.id}`}>{p.company_name}</Link>
                  <span className="muted small block">{p.client_name}</span>
                </td>
                <td>
                  <Status value={p.status} />
                </td>
                <td data-label="Salesperson">{p.salesperson_name}</td>
                <td data-label="Approved by">{p.approver || '–'}</td>
                <td data-label="Updated">{dateTime(p.updated_at)}</td>
                <td data-label="Sent">{p.sent_at ? dateTime(p.sent_at) : '–'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  )
}
