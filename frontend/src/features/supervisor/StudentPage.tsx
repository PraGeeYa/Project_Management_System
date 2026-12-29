import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { call, useApi } from './api.ts'
import type { RequestStatus, StudentMatches, Suggestion, User } from './api.ts'
import { Message, PersonName } from './parts.tsx'
import { toast } from './toast.ts'
import { Guard, PasswordForm, UserMenu } from './session.tsx'
import { Frame } from '../site/Frame.tsx'

const EMPTY = { title: '', keywords: '', abstract: '' }
const ORDER = ['First', 'Second', 'Third']
const STEPS = [
  ['submitted', 'Submitted', 'The coordinator has your topic and choices.'],
  ['review', 'Under review', 'The system has made a recommendation. The coordinator is checking it.'],
  ['confirmed', 'Confirmed', 'The coordinator has chosen your supervisor and co-supervisor.'],
  ['accepted', 'Accepted', 'Both lecturers have agreed to guide your team.'],
]
const words = (text: string) => text.trim().split(/\s+/).filter(Boolean).length

export default function StudentPage() {
  return <Guard role="student">{(user) => <Student user={user} />}</Guard>
}

function Student({ user }: { user: User }) {
  const { data: request, error, reload } = useApi<RequestStatus | null>('/student/request')
  const [view, setView] = useState<'home' | 'form' | 'password'>('home')
  // A student without a request starts with the form
  const page = view === 'home' && request === null ? 'form' : view
  return (
    <Frame>
      <div className="sv-top">
        <nav aria-label="Pages">
          {request && <button aria-current={page === 'home' ? 'page' : undefined} onClick={() => setView('home')}>My request</button>}
          {request?.status !== 'confirmed' && <button aria-current={page === 'form' ? 'page' : undefined} onClick={() => setView('form')}>{request ? 'Change my request' : 'Find supervisors'}</button>}
        </nav>
        <UserMenu user={user} onPassword={() => setView('password')} />
      </div>
      <main>
        {error && <Message kind="error">{error}</Message>}
        {page === 'password' && <PasswordForm onDone={() => setView('home')} />}
        {request !== undefined && page === 'form' && <TopicForm old={request} onSent={() => { reload(); setView('home') }} />}
        {request && page === 'home' && <Status request={request} onEdit={() => setView('form')} />}
      </main>
    </Frame>
  )
}

function TopicForm({ old, onSent }: { old: RequestStatus | null; onSent: () => void }) {
  const [form, setForm] = useState(old ? { title: old.title, keywords: old.keywords, abstract: old.abstract } : EMPTY)
  const [team, setTeam] = useState(old?.team ?? '')
  const [result, setResult] = useState<StudentMatches | null>(null)
  const [chosen, setChosen] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const heading = useRef<HTMLHeadingElement>(null)

  useEffect(() => {
    if (result) heading.current?.focus()
  }, [result])

  // Old matches are removed when the topic changes, so they can never be sent by mistake
  function change(part: Partial<typeof EMPTY>) {
    setForm({ ...form, ...part })
    setResult(null)
    setChosen([])
  }

  async function run(work: () => Promise<void>) {
    setBusy(true)
    setProblem('')
    try {
      await work()
    } catch (e) {
      setProblem((e as Error).message)
    }
    setBusy(false)
  }

  const find = (event: FormEvent) => {
    event.preventDefault()
    run(async () => {
      const found = await call<StudentMatches>('/student/matches', 'POST', form)
      setResult(found)
      const free = found.supervisors.filter((s) => s.has_place).map((s) => s.id)
      setChosen(old?.preferences.filter((id) => free.includes(id)) ?? [])
    })
  }
  const send = (event: FormEvent) => {
    event.preventDefault()
    run(async () => {
      await call('/student/request', old ? 'PUT' : 'POST', { ...form, team, preferences: chosen })
      toast('Your request is sent')
      onSent()
    })
  }
  const toggle = (id: string) =>
    setChosen(chosen.includes(id) ? chosen.filter((c) => c !== id) : [...chosen, id].slice(0, 3))
  function up(i: number) {
    const next = [...chosen]
    next.splice(i - 1, 2, chosen[i], chosen[i - 1])
    setChosen(next)
  }
  const nameOf = (id: string) => result?.supervisors.find((s) => s.id === id)?.name

  return (
    <>
      <div><h1>{old ? 'Change your request' : 'Find your supervisors'}</h1><p className="sv-gap">Describe your topic. You will see which lecturers fit it best, and why.</p></div>
      {old?.comment && <Message kind="warning">The coordinator wrote: {old.comment}</Message>}
      <form className="sv-card sv-form" onSubmit={find}>
        <h2>Your research topic</h2>
        <label>Research topic<input required minLength={5} maxLength={300} value={form.title}
          onChange={(e) => change({ title: e.target.value })} /></label>
        <label>Keywords<input maxLength={500} value={form.keywords} placeholder="machine learning, health, mobile app"
          onChange={(e) => change({ keywords: e.target.value })} /></label>
        <label>Abstract<textarea required minLength={20} maxLength={5000} rows={7} value={form.abstract}
          placeholder="What is the problem? What will you build? Which methods and data will you use? Who will use it?"
          onChange={(e) => change({ abstract: e.target.value })} />
          <small>{words(form.abstract)} words. At least 50 gives better matches.</small></label>
        <button className="primary" disabled={busy}>{busy && !result ? 'Checking…' : 'Find my supervisors'}</button>
      </form>
      {problem && <Message kind="error">{problem}</Message>}

      {result && (
        <>
          <section className="sv-card">
            <h2>Topic check</h2>
            {result.check.ready
              ? <p>Your topic is clear enough for matching.</p>
              : <ul>{result.check.advice.map((a) => <li key={a}>{a}</li>)}</ul>}
            {result.similar_exists && <Message kind="warning">Another project has a very similar topic. Explain what is new in yours, or ask the coordinator.</Message>}
            {result.check.topics.length > 0 && <p className="sv-topics">The system found: {result.check.topics.map((t) => <span key={t}>{t}</span>)}</p>}
          </section>

          <h2 ref={heading} tabIndex={-1} className="sv-step">Choose up to 3 supervisors</h2>
          {result.supervisors.length === 0 && <Message>No supervisor is available right now. Please ask the coordinator.</Message>}
          {result.supervisors.length > 0 && <div className="sv-choose">
            <div className="sv-stack">{result.supervisors.map((s) => (
              <SuggestionCard key={s.id} person={s} place={chosen.indexOf(s.id)} full={chosen.length === 3} onToggle={() => toggle(s.id)} />
            ))}</div>
            <form className="sv-card sv-form" onSubmit={send}>
              <h2>Your choices</h2>
              {chosen.length
                ? <ol className="sv-rank">{chosen.map((id, i) => <li key={id}><span><small>{ORDER[i]} choice</small>{nameOf(id)}</span>
                    {i > 0 ? <button type="button" aria-label={`Move ${nameOf(id)} up`} onClick={() => up(i)}>↑</button> : <span />}
                    <button type="button" aria-label={`Remove ${nameOf(id)}`} onClick={() => toggle(id)}>✕</button></li>)}</ol>
                : <p>Choose at least one supervisor from the list.</p>}
              <label>Team name<input required minLength={2} maxLength={100} value={team} onChange={(e) => setTeam(e.target.value)} /></label>
              <small>Your choices help, but the coordinator makes the final decision.</small>
              {problem && <Message kind="error">{problem}</Message>}
              <button className="primary" disabled={busy || !chosen.length}>{old ? 'Send again' : 'Send request'}</button>
            </form>
          </div>}
        </>
      )}
    </>
  )
}

function SuggestionCard({ person: s, place, full, onToggle }: {
  person: Suggestion; place: number; full: boolean; onToggle: () => void
}) {
  return (
    <article className={place >= 0 ? 'sv-card chosen' : 'sv-card'}>
      <div className="sv-suggest">
        <div>
          <PersonName name={s.name}>{[s.role, s.department].filter(Boolean).join(', ')}</PersonName>
          <span className={`sv-level ${s.level}`}>{s.level} match</span>{' '}
          <span className="sv-place">{s.has_place ? 'Has a free place' : 'No free place'}</span>
        </div>
        <button className={place >= 0 ? '' : 'primary'} aria-pressed={place >= 0} aria-label={`${place >= 0 ? 'Unselect' : 'Choose'} ${s.name}`}
          disabled={place < 0 && (full || !s.has_place)} onClick={onToggle}>
          {place >= 0 ? `${ORDER[place]} choice` : 'Choose'}
        </button>
      </div>
      <p>{s.reasons.length ? `Matches because ${s.reasons.join(', and ')}.` : 'No strong reason was found for this match.'}</p>
      {s.level === 'weak' && <p>Because this is a weak match, choosing this lecturer will not give extra points.</p>}
      {s.covered_topics.length > 0 && <p>Knows: {s.covered_topics.join(', ')}</p>}
      {s.papers.length > 0 && <details><summary>Related work</summary>
        <ul>{s.papers.map((p) => <li key={p.title}>{p.title}{p.year ? ` (${p.year})` : ''}</li>)}</ul></details>}
      {s.co_supervisors.length > 0 && <>
        <h4>Good co-supervisors with {s.name}</h4>
        <ul>{s.co_supervisors.map((c) => <li key={c.id}><strong>{c.name}</strong>: {c.adds.length ? `adds ${c.adds.join(', ')}` : 'has related experience'}</li>)}</ul>
      </>}
    </article>
  )
}

function Status({ request, onEdit }: { request: RequestStatus; onEdit: () => void }) {
  const step = request.accepted ? 3 : STEPS.findIndex(([key]) => key === request.status)
  return (
    <>
      <div><h1>{request.title}</h1><p className="sv-gap">{request.team}</p></div>
      <section className="sv-card">
        {request.status === 'returned'
          ? <><h2>Please change your request</h2><Message kind="warning">The coordinator wrote: {request.comment}</Message></>
          : <ol className="sv-steps">{STEPS.map(([key, label, about], i) => (
              <li key={key} className={i <= step ? 'done' : ''} aria-current={i === step ? 'step' : undefined}><strong>{label}</strong>{i === step && about}</li>))}</ol>}
        {request.status === 'confirmed' && <div className="sv-people">
          <PersonName name={request.supervisor ?? ''}>Supervisor</PersonName>
          <PersonName name={request.co_supervisor ?? ''}>Co-supervisor</PersonName>
        </div>}
        {request.status !== 'confirmed' && <div className="sv-actions"><button className={request.status === 'returned' ? 'primary' : ''} onClick={onEdit}>Change my request</button></div>}
      </section>
      <section className="sv-card">
        <h2>What you sent</h2>
        <h4>Your choices</h4>
        <ol>{request.choices.map((c) => <li key={c}>{c}</li>)}</ol>
        <h4>Abstract</h4>
        <p>{request.abstract}</p>
        {request.keywords && <><h4>Keywords</h4><p>{request.keywords}</p></>}
      </section>
    </>
  )
}
