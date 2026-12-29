import type { MouseEvent, ReactNode } from 'react'

export function Link({ to, className, current, children }: {
  to: string; className?: string; current?: boolean; children: ReactNode
}) {
  function go(event: MouseEvent) {
    // Pages with their own file, and "open in a new tab", work like normal links
    if (to.includes('.html') || location.pathname.includes('.html') || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    if (to !== location.pathname) history.pushState(null, '', to)
    dispatchEvent(new PopStateEvent('popstate'))
    scrollTo(0, 0)
  }
  return <a href={to} className={className} aria-current={current ? 'page' : undefined} onClick={go}>{children}</a>
}
