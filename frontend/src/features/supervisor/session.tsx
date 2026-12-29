import { useEffect, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { call, goHome, useApi } from './api.ts'
import type { Me, User } from './api.ts'
import { Frame } from '../site/Frame.tsx'
import { Message, Toasts } from './parts.tsx'
import { toast } from './toast.ts'

export function Secret({ label, value, onChange, isNew }: { label: string; value: string; onChange: (v: string) => void; isNew?: boolean }) {
  const [shown, setShown] = useState(false)
  return (
    <span className="sv-secret">
      <input aria-label={label} type={shown ? 'text' : 'password'} required minLength={isNew ? 8 : 1} maxLength={200} value={value}
        autoComplete={isNew ? 'new-password' : 'current-password'} onChange={(e) => onChange(e.target.value)} />
      <button type="button" aria-label={shown ? 'Hide password' : 'Show password'} onClick={() => setShown(!shown)}>{shown ? 'Hide' : 'Show'}</button>
    </span>
  )
}

/** Shows a page only to the right kind of user. The server checks the role again on every request. */
export function Guard({ role, children }: { role: User['role']; children: (user: User) => ReactNode }) {
  const { data, error } = useApi<Me>('/auth/me')
  const user = data?.user
  useEffect(() => {
    if (!data) return
    if (!user) location.replace('/login.html')
    else if (user.role !== role && !user.must_change) goHome(user)
  }, [data, user, role])
  if (error) return <Frame><main><Message kind="error">{error}</Message></main></Frame>
  if (user?.must_change) return <Frame><main><PasswordForm forced /></main></Frame>
  if (user?.role !== role) return <Frame><main /></Frame>
  if (!user.email) return <Frame><main><EmailForm /></main></Frame>
  return <>{children(user)}<Toasts /></>
}

/** For accounts that were made before sign-in used emails. */
function EmailForm() {
  const [email, setEmail] = useState('')
  const [problem, setProblem] = useState('')
  async function save(event: FormEvent) {
    event.preventDefault()
    setProblem('')
    try {
      goHome(await call<User>('/auth/email', 'POST', { email }))
    } catch (e) {
      setProblem((e as Error).message)
    }
  }
  return (
    <form className="sv-card sv-form" onSubmit={save} style={{ maxWidth: 460 }}>
      <h2>Add your email address</h2>
      <p>From now on you sign in with your email. Your password stays the same.</p>
      <label>Email<input type="email" required maxLength={200} autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
      {problem && <Message kind="error">{problem}</Message>}
      <button className="primary">Save email</button>
    </form>
  )
}

export function UserMenu({ user, onPassword }: { user: User; onPassword: () => void }) {
  async function leave() {
    await call('/auth/logout', 'POST').catch(() => null)
    location.replace('/login.html')
  }
  return (
    <div className="sv-user">
      <span><strong>{user.name}</strong><small>{user.email}</small></span>
      <button onClick={onPassword}>Change password</button>
      <button onClick={leave}>Sign out</button>
    </div>
  )
}

export function PasswordForm({ forced, onDone }: { forced?: boolean; onDone?: () => void }) {
  const [old, setOld] = useState('')
  const [fresh, setFresh] = useState('')
  const [problem, setProblem] = useState('')
  async function save(event: FormEvent) {
    event.preventDefault()
    setProblem('')
    try {
      const user = await call<User>('/auth/password', 'POST', { old, new: fresh })
      toast('Password changed')
      if (onDone) onDone()
      else goHome(user)
    } catch (e) {
      setProblem((e as Error).message)
    }
  }
  return (
    <form className="sv-card sv-form" onSubmit={save} style={{ maxWidth: 460 }}>
      <h2>{forced ? 'Choose your own password' : 'Change password'}</h2>
      {forced && <p>Your present password is temporary. Choose a new one to continue.</p>}
      <label>Present password<Secret label="Present password" value={old} onChange={setOld} /></label>
      <label>New password<Secret label="New password" value={fresh} onChange={setFresh} isNew /><small>At least 8 characters.</small></label>
      {problem && <Message kind="error">{problem}</Message>}
      <div className="sv-actions">{onDone && <button type="button" onClick={onDone}>Cancel</button>}<button className="primary">Change password</button></div>
    </form>
  )
}
