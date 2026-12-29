import { useState } from 'react'
import type { FormEvent } from 'react'
import { call, useApi } from './api.ts'
import type { LecturerHome, LecturerTeam } from './api.ts'
import { Loading, Message, Toasts } from './parts.tsx'
import { EntryPage } from './scene.tsx'
import { toast } from './toast.ts'
import { Frame } from '../site/Frame.tsx'

const TABS = ['My teams', 'Rate topics', 'My profile'] as const
const SCALE = ['Cannot supervise', 'Only a little', 'Could supervise', 'Know it well', 'My main area']

export default function LecturerPage() {
  const [typed, setTyped] = useState('')
  const [code, setCode] = useState('')
  const open = (event: FormEvent) => {
    event.preventDefault()
    setCode(typed.trim())
  }
  if (code) return <Home key={code} code={code} onLeave={() => setCode('')} />
  return (
    <EntryPage title="Guide the teams that fit your research">
      <div>
        <h2>Lecturer page</h2>
        <p>Answer your teams, rate topics and update your profile.</p>
        <form onSubmit={open}>
          <label>Your code<input required autoFocus value={typed} autoComplete="off" onChange={(e) => setTyped(e.target.value)} /></label>
          <button className="primary">Open my page</button>
        </form>
        <div className="more">
          <span>The FYP coordinator gives you this code. Please do not share it.</span>
          <a href="/login.html">Student or coordinator: sign in</a>
        </div>
      </div>
    </EntryPage>
  )
}

function Home({ code, onLeave }: { code: string; onLeave: () => void }) {
  const base = `/lecturer/${encodeURIComponent(code)}`
  const { data, error, reload } = useApi<LecturerHome>(base)
  const [tab, setTab] = useState<(typeof TABS)[number]>('My teams')
  const waiting = data?.teams.filter((t) => t.answer === 'waiting').length
  return (
    <Frame>
      <div className="sv-top">
        <nav aria-label="Sections">
          {TABS.map((t) => <button key={t} aria-current={t === tab ? 'page' : undefined} onClick={() => setTab(t)}>
            {t}{t === 'My teams' && waiting ? ` (${waiting})` : ''}</button>)}
        </nav>
        <div className="sv-user"><span><strong>{data?.name}</strong><small>{data?.role}</small></span><button onClick={onLeave}>Close page</button></div>
      </div>
      <main>
        {error && <><Message kind="error">{error}</Message><div><button onClick={onLeave}>Try another code</button></div></>}
        {!data && !error && <Loading />}
        {data && tab === 'My teams' && (data.teams.length
          ? data.teams.map((t) => <Team key={t.project_id} team={t} base={base} onDone={reload} />)
          : <Message>No team is assigned to you yet.</Message>)}
        {data && tab === 'Rate topics' && <Ratings home={data} base={base} onDone={reload} />}
        {data && tab === 'My profile' && <Profile home={data} base={base} onDone={reload} />}
      </main>
      <Toasts />
    </Frame>
  )
}

function Team({ team: t, base, onDone }: { team: LecturerTeam; base: string; onDone: () => void }) {
  const [declining, setDeclining] = useState(false)
  const [reason, setReason] = useState('')
  const [problem, setProblem] = useState('')
  async function answer(accept: boolean) {
    try {
      await call(`${base}/teams/${t.project_id}`, 'PUT', { accept, reason })
      toast(accept ? 'You accepted the team' : 'You declined the team')
      setDeclining(false)
      setProblem('')
      onDone()
    } catch (e) {
      setProblem((e as Error).message)
    }
  }
  return (
    <article className="sv-card">
      <h2>{t.title}</h2>
      <small>{[t.team, `You are the ${t.role.toLowerCase()}`, `with ${t.partner}`].filter(Boolean).join(' · ')}</small>
      <p className="sv-gap">{t.abstract}</p>
      {t.answer === 'accepted' && <p><strong>You accepted this team.</strong></p>}
      {t.answer === 'declined' && <p><strong>You declined this team.</strong> Reason: {t.reason}</p>}
      {declining && <div className="sv-change"><label className="wide">Why can you not take this team?
        <input value={reason} maxLength={1000} onChange={(e) => setReason(e.target.value)} /></label></div>}
      {problem && <Message kind="error">{problem}</Message>}
      <div className="sv-actions">
        {t.answer !== 'declined' && <button onClick={() => setDeclining(!declining)}>{declining ? 'Cancel' : 'Decline'}</button>}
        {declining
          ? <button className="primary" disabled={!reason.trim()} onClick={() => answer(false)}>Send decline</button>
          : t.answer !== 'accepted' && <button className="primary" onClick={() => answer(true)}>Accept</button>}
      </div>
    </article>
  )
}

function Ratings({ home, base, onDone }: { home: LecturerHome; base: string; onDone: () => void }) {
  const [problem, setProblem] = useState('')
  const done = home.topics.filter((t) => t.rating).length
  async function act(path: string, method: string, body?: object) {
    try {
      await call(`${base}${path}`, method, body)
      setProblem('')
      onDone()
    } catch (e) {
      setProblem((e as Error).message)
    }
  }
  if (!home.agreed) {
    return (
      <section className="sv-card">
        <h2>Help us test the system</h2>
        <p className="sv-gap">Please rate {home.topics.length} research topics. For each one, tell us how well you could supervise it.
          We compare your answers with the system’s scores for a final year research project.</p>
        <ul>
          <li>Taking part is your choice, and it does not change which teams you get.</li>
          <li>Your name is not shown in the results or in the exported data.</li>
          <li>You can delete all your ratings at any time on this page.</li>
        </ul>
        {problem && <Message kind="error">{problem}</Message>}
        <div className="sv-actions"><button className="primary" onClick={() => act('/agree', 'POST')}>I agree to take part</button></div>
      </section>
    )
  }
  return (
    <>
      <section className="sv-card">
        <h2>How well could you supervise each topic?</h2>
        <p>{done} of {home.topics.length} rated. Each answer is saved when you choose it.
          {done === home.topics.length && ' Thank you, you have finished.'}</p>
      </section>
      {problem && <Message kind="error">{problem}</Message>}
      {home.topics.map((t) => (
        <article key={t.id} className="sv-card">
          <h3>{t.title}</h3>
          <p>{t.abstract}</p>
          <fieldset className="sv-scale"><legend>Your rating</legend>
            {SCALE.map((label, i) => (
              <label key={label}><input type="radio" name={t.id} checked={t.rating === i + 1}
                onChange={() => act(`/ratings/${t.id}`, 'PUT', { rating: i + 1 })} /><span><strong>{i + 1}</strong> {label}</span></label>
            ))}
          </fieldset>
        </article>
      ))}
      <div className="sv-actions"><button onClick={() => act('/ratings', 'DELETE')}>Delete my ratings and stop taking part</button></div>
    </>
  )
}

function Profile({ home, base, onDone }: { home: LecturerHome; base: string; onDone: () => void }) {
  const [form, setForm] = useState({
    interests: home.interests, available: home.available,
    max_supervise: home.max_supervise, max_co_supervise: home.max_co_supervise,
  })
  const [problem, setProblem] = useState('')
  async function save(event: FormEvent) {
    event.preventDefault()
    setProblem('')
    try {
      await call(`${base}/profile`, 'PUT', form)
      toast('Profile saved')
      onDone()
    } catch (e) {
      setProblem((e as Error).message)
    }
  }
  return (
    <form className="sv-card sv-form" onSubmit={save}>
      <h2>My profile</h2>
      {home.papers < 3 && <Message kind="warning">The system knows only {home.papers} of your papers. Add your research interests, so students can find you.</Message>}
      <label>Research interests<textarea rows={5} maxLength={2000} value={form.interests}
        placeholder="machine learning; health informatics; mobile apps"
        onChange={(e) => setForm({ ...form, interests: e.target.value })} /><small>Separate them with a semicolon (;).</small></label>
      <div className="sv-change">
        <label>Teams I can supervise<input type="number" min="0" max="10" required value={form.max_supervise}
          onChange={(e) => setForm({ ...form, max_supervise: Number(e.target.value) })} /><small>{home.used} used now</small></label>
        <label>Teams I can co-supervise<input type="number" min="0" max="10" required value={form.max_co_supervise}
          onChange={(e) => setForm({ ...form, max_co_supervise: Number(e.target.value) })} /><small>{home.co_used} used now</small></label>
        <label className="check"><input type="checkbox" checked={form.available}
          onChange={(e) => setForm({ ...form, available: e.target.checked })} />Available this semester</label>
      </div>
      {!home.can_supervise && <p>The coordinator has set you as co-supervisor only.</p>}
      {problem && <Message kind="error">{problem}</Message>}
      <button className="primary">Save</button>
    </form>
  )
}
