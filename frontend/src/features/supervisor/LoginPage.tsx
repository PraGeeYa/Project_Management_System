import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { call, goHome, useApi } from './api.ts'
import type { Me, User } from './api.ts'
import { Message } from './parts.tsx'
import { EntryPage } from './scene.tsx'
import { Secret } from './session.tsx'

export default function LoginPage() {
  const { data, error } = useApi<Me>('/auth/me')
  const [joining, setJoining] = useState(false)
  useEffect(() => {
    if (data?.user) goHome(data.user)
  }, [data])
  return (
    <EntryPage title="Find the right supervisor for your research">
        {error ? <Message kind="error">{error}</Message>
          : data && !data.user && (data.needs_admin ? <Account key="admin" kind="first-admin" />
            : joining ? <Account key="join" kind="register" onBack={() => setJoining(false)} />
              : <SignIn onJoin={() => setJoining(true)} />)}
    </EntryPage>
  )
}

function SignIn({ onJoin }: { onJoin: () => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  async function enter(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setProblem('')
    try {
      goHome(await call<User>('/auth/login', 'POST', { email, password }))
    } catch (e) {
      setProblem((e as Error).message)
      setBusy(false)
    }
  }
  return (
    <div>
      <h2>Sign in</h2>
      <p>Use the email and password of your account.</p>
      <form onSubmit={enter}>
        <label>Email<input required autoFocus inputMode="email" maxLength={200} autoComplete="username" placeholder="it12345678@my.sliit.lk" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label>Password<Secret label="Password" value={password} onChange={setPassword} /></label>
        {problem && <Message kind="error">{problem}</Message>}
        <button className="primary" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
      <div className="more">
        <span>New student? <button className="link" onClick={onJoin}>Create an account</button></span>
        <span>Forgot your password? Ask the coordinator to reset it.</span>
        <a href="/lecturer.html">Lecturers: open your page with a code</a>
      </div>
    </div>
  )
}

function Account({ kind, onBack }: { kind: 'register' | 'first-admin'; onBack?: () => void }) {
  const admin = kind === 'first-admin'
  const [form, setForm] = useState({ email: '', student_id: '', name: '', password: '' })
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  async function create(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setProblem('')
    try {
      goHome(await call<User>(`/auth/${kind}`, 'POST', form))
    } catch (e) {
      setProblem((e as Error).message)
      setBusy(false)
    }
  }
  return (
    <div>
      <h2>{admin ? 'Create the first admin' : 'Create a student account'}</h2>
      <p>{admin ? 'This account is for the FYP coordinator. You see this page only once.' : 'One person from each team sends the request, so the team leader should do this.'}</p>
      <form onSubmit={create}>
        <label>Full name<input required autoFocus minLength={2} maxLength={100} autoComplete="name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
        {!admin && <label>Student ID<input required maxLength={20} placeholder="IT12345678" value={form.student_id} onChange={(e) => setForm({ ...form, student_id: e.target.value })} /></label>}
        <label>Email<input type="email" required maxLength={200} autoComplete="email" placeholder={admin ? 'name@sliit.lk' : 'it12345678@my.sliit.lk'} value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
        <label>Password<Secret label="Password" value={form.password} onChange={(password) => setForm({ ...form, password })} isNew /><small>At least 8 characters.</small></label>
        {problem && <Message kind="error">{problem}</Message>}
        <button className="primary" disabled={busy}>{admin ? 'Create admin' : 'Create account'}</button>
      </form>
      {onBack && <div className="more"><span>Already have an account? <button className="link" onClick={onBack}>Sign in</button></span></div>}
    </div>
  )
}
