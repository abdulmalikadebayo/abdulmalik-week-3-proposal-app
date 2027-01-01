import type { Proposal } from '../types'

/** What a manager should weigh before approving. None of it blocks the decision. */
export function DecisionNotes({ proposal }: { proposal: Proposal }) {
  const kept = proposal.conflicts.filter((conflict) => conflict.kept)
  const figures = proposal.sections.flatMap((section) => section.confirmed_figures)
  if (!kept.length && !figures.length && !proposal.questions.length) return null

  return (
    <div className="notes">
      <h3>Check before you decide</h3>
      <ul>
        {kept.map((conflict, index) => (
          <li key={index}>
            {conflict.problem ? (
              <>The salesperson accepted this concern: {conflict.problem}</>
            ) : (
              <>
                The salesperson kept “{conflict.form_value}”, but {conflict.material_name} says “
                {conflict.material_value}”.
              </>
            )}
          </li>
        ))}
        {figures.length > 0 && (
          <li>Added by the salesperson, not in the form or notes: {figures.join(', ')}</li>
        )}
      </ul>
      {proposal.questions.length > 0 && (
        <details>
          <summary>Questions Claude asked the salesperson ({proposal.questions.length})</summary>
          <p className="muted small">The app does not check whether these were answered.</p>
          <ul>
            {proposal.questions.map((question) => (
              <li key={question}>{question}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}
