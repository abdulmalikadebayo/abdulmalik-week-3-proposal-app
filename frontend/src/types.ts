export type Status =
  | 'draft'
  | 'in_review'
  | 'approved'
  | 'sending'
  | 'send_failed'
  | 'send_unconfirmed'
  | 'sent'

export type Action =
  | 'edit'
  | 'submit'
  | 'withdraw'
  | 'notify'
  | 'decide'
  | 'send'
  | 'resolve_send'
  | 'revise'
  | 'link'
  | 'test_failure'

export type Role = 'sales' | 'manager'

export interface Profile {
  id: number
  role: Role
  user: { id: number; username: string; email: string; first_name: string; last_name: string }
}

export interface Intake {
  client_name: string
  client_email: string
  company_name: string
  date_of_call: string | null
  salesperson_name: string
  client_needs_summary: string
  project_scope: string
  goals_and_objectives: string
  recommended_services: string
  proposed_timeline: string
  estimated_pricing: string
}

export interface ProposalSummary {
  id: number
  client_name: string
  company_name: string
  salesperson_name: string
  status: Status
  owner: string
  approver: string
  sent_at: string | null
  created_at: string
  updated_at: string
}

export interface Section {
  key: string
  title: string
  body: string
  version: number
  sources: string[]
  confirmed_figures: string[]
  is_stale: boolean
  note: string
  versions: { id: number; version: number; body: string; created_at: string }[]
}

export interface Blocker {
  code:
    | 'not_drafted'
    | 'missing'
    | 'figure'
    | 'stale'
    | 'conflict'
    | 'concern'
    | 'unchecked'
    | 'job_running'
    | 'characters'
  section: string
  message: string
  figure?: string
  index?: number
}

/** A form answer that disagrees with a material, or a problem Claude found in the form. */
export interface Conflict {
  form_value?: string
  material_name?: string
  material_value?: string
  problem?: string
  /** The salesperson chose to leave the form as it is. */
  kept?: boolean
}

export interface HistoryEvent {
  id: number
  kind: string
  message: string
  reference: string
  actor: string
  created_at: string
}

export interface Proposal extends ProposalSummary, Intake {
  company_name: string
  client_name: string
  salesperson_name: string
  version: number
  revision: number
  questions: string[]
  conflicts: Conflict[]
  link_enabled: boolean
  revised_from: number | null
  revised_by: number | null
  is_replaced: boolean
  sections: Section[]
  materials: { id: number; name: string; characters: number }[]
  events: HistoryEvent[]
  possible_duplicate: number | null
  is_drafting: boolean
  blockers: Blocker[]
  actions: Action[]
  client_link: string
  test_failure: string
}

export interface ClientProposal {
  client_name: string
  company_name: string
  salesperson_name: string
  date_of_call: string
  sections: { key: string; title: string; body: string; note: string }[]
}
