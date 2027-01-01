import { renderToStaticMarkup } from 'react-dom/server'
import { expect, test } from 'vitest'
import type { Proposal } from '../types'
import { DecisionNotes } from './DecisionNotes'

const show = (changes: Partial<Proposal>) =>
  renderToStaticMarkup(
    <DecisionNotes
      proposal={{ conflicts: [], questions: [], sections: [], ...changes } as unknown as Proposal}
    />,
  )
const conflict = { form_value: '$12,000', material_name: 'Notes', material_value: '$10,000' }

test('the manager sees kept conflicts and open questions', () => {
  const html = show({ conflicts: [{ ...conflict, kept: true }], questions: ['Who signs?'] })
  expect(html).toContain('$12,000')
  expect(html).toContain('$10,000')
  expect(html).toContain('Who signs?')
})

test('the manager sees a concern the salesperson accepted', () => {
  const html = show({ conflicts: [{ problem: '1 day is too short.', kept: true }] })
  expect(html).toContain('accepted this concern: 1 day is too short.')
})

test('a conflict fixed in the form is not shown', () => {
  expect(show({ conflicts: [{ ...conflict, kept: false }] })).toBe('')
})
