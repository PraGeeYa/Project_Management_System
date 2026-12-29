import { useEffect, useRef, useState } from 'react'
import type { MouseEvent, ReactNode } from 'react'
import '../supervisor/supervisor.css'
import './site.css'
import { Brand } from '../supervisor/parts.tsx'
import { PARTS } from './components.ts'
import { Link } from './Link.tsx'
import { useAccount } from './hooks.ts'

/** Every page of the system is inside this frame: the navigation bar on top and the footer below. */
export function Frame({ path = location.pathname, kind = '', children }: { path?: string; kind?: string; children: ReactNode }) {
  const account = useAccount()
  const [open, setOpen] = useState(false)
  const parts = useRef<HTMLDetailsElement>(null)
  // Close the menus after a page change, a click elsewhere, or Escape
  useEffect(() => {
    const shut = () => { parts.current?.removeAttribute('open'); setOpen(false) }
    const click = (e: Event) => { if (!parts.current?.contains(e.target as Node)) parts.current?.removeAttribute('open') }
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') shut() }
    addEventListener('popstate', shut)
    addEventListener('click', click)
    addEventListener('keydown', key)
    return () => {
      removeEventListener('popstate', shut)
      removeEventListener('click', click)
      removeEventListener('keydown', key)
    }
  }, [])
  return (
    <div className={`sv framed ${kind}`}>
      <a className="skip" href="#content" onClick={skip}>Skip to the content</a>
      <header className={open ? 'site-nav open' : 'site-nav'}>
        <Brand />
        <button className="menu" aria-expanded={open} aria-controls="site-links" onClick={() => setOpen(!open)}>{open ? 'Close' : 'Menu'}</button>
        <nav id="site-links" aria-label="Website">
          <Link to="/" current={path === '/'}>Home</Link>
          <details ref={parts}>
            <summary className={PARTS.some((p) => p.path === path) ? 'on' : ''}>System</summary>
            <div className="site-drop">{PARTS.map((p) => (
              <Link key={p.path} to={p.path} current={path === p.path}><strong>{p.name}</strong><small>{p.open ? 'Ready to use' : 'Being built'}</small></Link>))}</div>
          </details>
          <Link to="/about" current={path === '/about'}>About</Link>
          <Link to="/help" current={path === '/help'}>Help</Link>
          <Link to="/contact" current={path === '/contact'}>Contact</Link>
          <Link to={account.to} className="cta" current={path === account.to}>{account.name}</Link>
        </nav>
      </header>
      {children}
      <Footer />
    </div>
  )
}

function skip(event: MouseEvent) {
  // Without changing the address, because the admin pages use it
  event.preventDefault()
  const main = document.querySelector('main')
  main?.setAttribute('tabindex', '-1')
  main?.focus()
}

function Footer() {
  return (
    <footer className="site-foot">
      <div>
        <Brand />
        <p>One place for undergraduate research projects, from the first team meeting to the final viva.</p>
      </div>
      <nav aria-label="System">
        <h2>System</h2>
        {PARTS.map((p) => <Link key={p.path} to={p.path}>{p.name}</Link>)}
      </nav>
      <nav aria-label="Information">
        <h2>Information</h2>
        <Link to="/about">About</Link><Link to="/help">Help</Link><Link to="/contact">Contact</Link><Link to="/privacy">Privacy</Link>
      </nav>
      <nav aria-label="Sign in">
        <h2>Sign in</h2>
        <a href="/login.html">Students and coordinators</a><a href="/lecturer.html">Lecturers</a>
      </nav>
      <p className="end">A final year research project by four IT students at SLIIT, 2026. This is not an official SLIIT website.</p>
    </footer>
  )
}
