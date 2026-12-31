import { useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { request } from '../api'
import { Body } from '../components/Body'
import { longDate } from '../format'
import type { ClientProposal as Data } from '../types'

export function ClientProposal() {
  const { token } = useParams()
  const [proposal, setProposal] = useState<Data | null>(null)
  const [error, setError] = useState<Error | null>(null)

  useEffect(() => {
    request<Data>(`/public/proposals/${token}/`)
      .then((data) => {
        setProposal(data)
        document.title = `Proposal for ${data.company_name}`
      })
      .catch(setError)
  }, [token])

  if (error) {
    return (
      <main className="client">
        <p className="brand">Koya Talent</p>
        <h1>We can't show this proposal</h1>
        <p>{error.message}</p>
      </main>
    )
  }
  if (!proposal) return <p className="client muted">Loading…</p>

  return (
    <main className="client">
      <p className="brand">Koya Talent</p>
      <h1 className="wrap">Proposal for {proposal.company_name}</h1>
      <p className="muted">
        Prepared for {proposal.client_name} by {proposal.salesperson_name}
        <br />
        {longDate(proposal.date_of_call)}
      </p>
      <a className="button" href={`/api/public/proposals/${token}/pdf/`}>
        Open as PDF
      </a>
      {proposal.sections.map((section) => (
        <section key={section.key}>
          <h2>{section.title}</h2>
          <Body text={section.body} />
          {section.note && <p className="muted small">{section.note}</p>}
        </section>
      ))}
      <p>Looking forward to working together.</p>
      <p>
        Warm regards,
        <br />
        {proposal.salesperson_name}
        <br />
        Koya Talent
      </p>
    </main>
  )
}
