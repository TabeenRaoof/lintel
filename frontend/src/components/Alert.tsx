import type { ReactNode } from 'react'

type Tone = 'success' | 'warning' | 'danger' | 'info'

interface AlertProps {
  tone: Tone
  title?: string
  children?: ReactNode
}

/**
 * A coloured message box. Errors and warnings use role="alert" so screen readers announce them
 * as soon as they appear; success and info use the politer role="status".
 */
export function Alert({ tone, title, children }: AlertProps) {
  const role = tone === 'danger' || tone === 'warning' ? 'alert' : 'status'
  return (
    <div className={`alert alert-${tone}`} role={role}>
      {title && <p className="alert-title">{title}</p>}
      {children}
    </div>
  )
}
