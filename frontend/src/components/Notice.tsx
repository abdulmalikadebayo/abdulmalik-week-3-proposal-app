import { useEffect, useRef, type ReactNode } from 'react'
import { ApiError } from '../api'
import type { Blocker } from '../types'

interface Props {
  tone?: 'error' | 'warning' | 'info'
  error?: unknown
  reference?: string
  children?: ReactNode
}

export function Notice({ tone = 'error', error, reference, children }: Props) {
  const problem = error instanceof Error ? error : null
  const code = reference || (problem instanceof ApiError ? problem.reference : '')
  const reasons = ((problem instanceof ApiError && problem.data.blockers) || []) as Blocker[]

  // A new failure is brought into view, in case the page is scrolled past it.
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (problem) box.current?.scrollIntoView?.({ block: 'nearest' })
  }, [problem])

  return (
    <div ref={box} className={`notice ${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
      {problem && <p>{problem.message}</p>}
      {reasons.length > 0 && (
        <ul>
          {reasons.map((reason, index) => (
            <li key={index}>{reason.message}</li>
          ))}
        </ul>
      )}
      {children}
      {code && <p className="reference">Reference {code}</p>}
    </div>
  )
}
