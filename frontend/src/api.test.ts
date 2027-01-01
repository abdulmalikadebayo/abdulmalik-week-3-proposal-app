import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ApiError, getToken, onSignedOut, request, setToken } from './api'

function answer(status: number, body: unknown) {
  const fetch = vi.fn(async () => new Response(JSON.stringify(body), { status }))
  vi.stubGlobal('fetch', fetch)
  return fetch as unknown as ReturnType<typeof vi.fn>
}

beforeEach(() => setToken('abc'))
afterEach(() => vi.unstubAllGlobals())

test('sends the token and a JSON body', async () => {
  const fetch = answer(200, { id: 1 })
  expect(await request('/proposals/', { body: { a: 1 } })).toEqual({ id: 1 })
  const [url, options] = fetch.mock.calls[0]
  expect(url).toBe('/api/proposals/')
  expect(options.method).toBe('POST')
  expect(options.headers.Authorization).toBe('Token abc')
  expect(options.body).toBe('{"a":1}')
})

test('keeps the message, reference and extra data of a failure', async () => {
  answer(409, { error: 'Changed', reference: 'AB12', current: 'Text' })
  const error = await request<never>('/x/').catch((e: ApiError) => e)
  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({ status: 409, message: 'Changed', reference: 'AB12' })
  expect(error.data.current).toBe('Text')
})

test('explains a network failure', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
  await expect(request('/x/')).rejects.toThrow(/could not reach/i)
})

test('explains an answer that is not JSON', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('<html>502</html>', { status: 502 })))
  await expect(request('/x/')).rejects.toThrow(/502/)
})

test('signs out when the token is no longer valid', async () => {
  answer(401, { error: 'Invalid token.' })
  const signedOut = vi.fn()
  const stop = onSignedOut(signedOut)
  await expect(request('/x/')).rejects.toThrow()
  stop()
  expect(signedOut).toHaveBeenCalledOnce()
  expect(getToken()).toBeNull()
})

test('explains a file the host refuses for its size', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('Too large', { status: 413 })))
  await expect(request('/x/')).rejects.toThrow('This file is larger than 4 MB.')
})
