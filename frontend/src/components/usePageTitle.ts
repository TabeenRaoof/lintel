import { useEffect } from 'react'

/** Sets the browser tab title, e.g. "Sign in · Lintel". */
export function usePageTitle(title: string) {
  useEffect(() => {
    document.title = title ? `${title} · Lintel` : 'Lintel'
  }, [title])
}
