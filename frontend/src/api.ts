const TOKEN_KEY = 'koya-token'
const SIGNED_OUT = 'koya-signed-out'

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly reference = '',
    readonly data: Record<string, unknown> = {},
  ) {
    super(message)
  }
}

export const getToken = () => localStorage.getItem(TOKEN_KEY)

export function setToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

export function onSignedOut(listener: () => void) {
  window.addEventListener(SIGNED_OUT, listener)
  return () => window.removeEventListener(SIGNED_OUT, listener)
}

/** Another tab signed in or out, so this tab would show the wrong person. */
export function onOtherTab(listener: () => void) {
  const check = (event: StorageEvent) => {
    if (event.key === TOKEN_KEY || event.key === null) listener()
  }
  window.addEventListener('storage', check)
  return () => window.removeEventListener('storage', check)
}

interface Options {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  body?: unknown
}

async function send(path: string, { method, body }: Options): Promise<Response> {
  const token = getToken()
  const isForm = body instanceof FormData
  const headers: Record<string, string> = {}
  if (token) headers.Authorization = `Token ${token}`
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method: method ?? (body === undefined ? 'GET' : 'POST'),
      headers,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'We could not reach the server. Check your connection and try again.')
  }
  if (response.ok) return response

  const data = await response.json().catch(() => ({}))
  if (response.status === 401 && token) {
    setToken(null)
    window.dispatchEvent(new Event(SIGNED_OUT))
  }
  // The host refuses a very large file before it reaches the app.
  const fallback =
    response.status === 413
      ? 'This file is larger than 4 MB.'
      : `The server had a problem (${response.status}). Try again soon.`
  throw new ApiError(
    response.status,
    data.error ?? fallback,
    data.reference,
    data,
  )
}

export async function request<T>(path: string, options: Options = {}): Promise<T> {
  const response = await send(path, options)
  return response.json()
}

export async function download(path: string, name: string) {
  const blob = await (await send(path, {})).blob()
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = name
  link.click()
  URL.revokeObjectURL(link.href)
}
