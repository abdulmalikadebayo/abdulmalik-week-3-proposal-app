import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { AuthProvider } from '../auth'
import { ProposalDetail } from './ProposalDetail'

let root: Root
let page: HTMLElement

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  localStorage.clear()
  page = document.body.appendChild(document.createElement('div'))
  root = createRoot(page)
})
afterEach(async () => {
  await act(async () => root.unmount())
  page.remove()
  vi.unstubAllGlobals()
})

async function open(kind: string) {
  const event = { id: 1, kind, message: 'It failed.', reference: 'AB12CD34', actor: '' }
  const proposal = {
    id: 2,
    status: 'draft',
    actions: ['edit'],
    sections: [],
    blockers: [],
    questions: [],
    conflicts: [],
    materials: [],
    events: [{ ...event, created_at: '2027-01-01T10:17:40+01:00' }],
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify(proposal))),
  )
  await act(async () =>
    root.render(
      <AuthProvider>
        <MemoryRouter initialEntries={['/proposals/2']}>
          <Routes>
            <Route path="/proposals/:id" element={<ProposalDetail />} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    ),
  )
}
const banner = () => page.querySelector('[role="alert"]')
const history = () => page.querySelector('.history')!.textContent

test('a failed draft is still shown when the page is opened again', async () => {
  await open('draft_failed')
  expect(banner()!.textContent).toContain('AB12CD34')
})

test('a refused file stays in the history only', async () => {
  await open('material_failed')
  expect(history()).toContain('AB12CD34')
  expect(banner()).toBeNull()
})
