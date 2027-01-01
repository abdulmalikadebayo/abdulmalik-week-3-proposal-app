import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ApiError, setToken } from '../api'
import { AuthProvider, useAuth } from '../auth'
import { Notice } from '../components/Notice'
import { Login } from './Login'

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

function Page() {
  return useAuth().profile ? <p>Signed in</p> : <Login />
}
const show = () =>
  act(async () =>
    root.render(
      <AuthProvider>
        <Page />
      </AuthProvider>,
    ),
  )
const choose = (role: string) =>
  act(async () => page.querySelector<HTMLInputElement>(`input[value="${role}"]`)!.click())

test('the button says which role is signing in', async () => {
  await show()
  expect(page.querySelector('button')!.textContent).toBe('Sign in as Sales')
  await choose('manager')
  expect(page.querySelector('button')!.textContent).toBe('Sign in as Manager')
})

test('sends the chosen role and shows why it was refused', async () => {
  const message = 'This is a Sales account. Choose Sales to sign in.'
  const fetch = vi.fn(
    async (_url: string, _options: RequestInit) =>
      new Response(JSON.stringify({ error: message }), { status: 400 }),
  )
  vi.stubGlobal('fetch', fetch)
  await show()
  await choose('manager')
  await act(async () =>
    page
      .querySelector('form')!
      .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })),
  )
  expect(JSON.parse(String(fetch.mock.calls[0][1].body)).role).toBe('manager')
  expect(page.querySelector('[role="alert"]')!.textContent).toContain(message)
})

test('says so when the session has ended', async () => {
  setToken('old')
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{"error":"x"}', { status: 401 })))
  await show()
  expect(page.textContent).toContain('Your session has ended. Sign in again.')
})

test('a tab reloads when another tab signs in as someone else', async () => {
  const reload = vi.fn()
  vi.stubGlobal('location', { reload })
  await show()
  window.dispatchEvent(new StorageEvent('storage', { key: 'koya-role' }))
  expect(reload).not.toHaveBeenCalled()
  window.dispatchEvent(new StorageEvent('storage', { key: 'koya-token' }))
  expect(reload).toHaveBeenCalledOnce()
})

test('a refused submission lists every reason', async () => {
  const error = new ApiError(409, 'This proposal is not ready to submit.', '', {
    blockers: [{ message: 'Estimated pricing is blank in the form.' }],
  })
  await act(async () => root.render(<Notice error={error} />))
  expect(page.querySelector('li')!.textContent).toBe('Estimated pricing is blank in the form.')
})
