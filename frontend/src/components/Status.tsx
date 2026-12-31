import { STATUS_LABELS } from '../format'
import type { Status as StatusName } from '../types'

export function Status({ value }: { value: StatusName }) {
  return <span className={`status ${value}`}>{STATUS_LABELS[value]}</span>
}
