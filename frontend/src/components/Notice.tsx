import type { ReactNode } from 'react'
import { ApiError } from '../api'

interface Props {
  tone?: 'error' | 'warning' | 'info'
  error?: unknown
  reference?: string
  children?: ReactNode
}

export function Notice({ tone = 'error', error, reference, children }: Props) {
  const problem = error instanceof Error ? error : null
  const code = reference || (problem instanceof ApiError ? problem.reference : '')
  return (
    <div className={`notice ${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
      {problem && <p>{problem.message}</p>}
      {children}
      {code && <p className="reference">Reference {code}</p>}
    </div>
  )
}
