import { useRef, useState } from 'react'

/**
 * Shows a URL in a read-only box with a "Copy link" button.
 *
 * navigator.clipboard only works on secure pages (https or localhost), so if it's missing or
 * fails we select the text instead and ask the user to copy it themselves.
 */
export function CopyLink({ url, label }: { url: string; label: string }) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [status, setStatus] = useState('')

  async function copy() {
    try {
      await navigator.clipboard.writeText(url)
      setStatus('Link copied.')
    } catch {
      inputRef.current?.select()
      setStatus('Press Ctrl+C (or ⌘+C) to copy the selected link.')
    }
  }

  return (
    <div className="copy-link">
      <label htmlFor="private-link">{label}</label>
      <div className="copy-link-row">
        <input
          id="private-link"
          ref={inputRef}
          type="text"
          readOnly
          value={url}
          onFocus={(event) => event.target.select()}
        />
        <button type="button" className="button button-primary" onClick={copy}>
          Copy link
        </button>
      </div>
      <p className="copy-link-status" role="status" aria-live="polite">
        {status}
      </p>
    </div>
  )
}
