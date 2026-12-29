import { useState } from 'react'
import type { FormEvent } from 'react'
import { call, useApi } from './api.ts'
import type { Account, User } from './api.ts'
import { Message, PersonName } from './parts.tsx'

export default function AccountsTab({ me }: { me: User }) {
  const { data, error, reload } = useApi<Account[]>('/auth/users')
  const [given, setGiven] = useState<{ email: string; password: string } | null>(null)
  const [form, setForm] = useState({ email: '', name: '' })
  const [asking, setAsking] = useState('')
  const [problem, setProblem] = useState('')
  async function act(path: string, body?: object) {
    setProblem('')
    setGiven(null)
    setAsking('')
    try {
      setGiven(await call('/auth' + path, 'POST', body))
      setForm({ email: '', name: '' })
      reload()
    } catch (e) {
      setProblem((e as Error).message)
    }
  }
  if (error) return <Message kind="error">{error}</Message>
  return (
    <>
      {given && <section className="sv-card"><h2>Temporary password for {given.email}</h2>
        <p className="sv-gap"><code>{given.password}</code></p>
        <p className="sv-gap">Give it only to this person. It is shown once, and they must change it when they sign in.</p></section>}
      {problem && <Message kind="error">{problem}</Message>}
      <section className="sv-card">
        <div className="sv-scroll"><table>
          <thead><tr><th>Name</th><th>Account</th><th>Student ID</th><th>Team</th><th></th></tr></thead>
          <tbody>{data?.map((u) => <tr key={u.username}><td><PersonName name={u.name}>{u.email || 'No email yet'}</PersonName></td>
            <td>{u.role === 'admin' ? 'Admin' : 'Student'}{u.must_change && <><br /><small>Temporary password</small></>}</td><td>{u.role === 'student' && u.username}</td><td>{u.team || (u.role === 'student' && 'No request yet')}</td>
            <td>{u.username === me.username ? 'You' : asking === u.username
              ? <><button className="primary" onClick={() => act(`/users/${encodeURIComponent(u.username)}/reset`)}>Yes, reset</button>{' '}<button onClick={() => setAsking('')}>Cancel</button></>
              : <button aria-label={`Reset password of ${u.name}`} onClick={() => setAsking(u.username)}>Reset password</button>}</td></tr>)}</tbody>
        </table></div>
      </section>
      <form className="sv-card sv-form" onSubmit={(e: FormEvent) => { e.preventDefault(); act('/admins', form) }}>
        <h2>Add another admin</h2>
        <div className="sv-change">
          <label>Full name<input required minLength={2} maxLength={100} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
          <label>Email<input type="email" required maxLength={200} value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
        </div>
        <button className="primary">Add admin</button>
      </form>
    </>
  )
}
