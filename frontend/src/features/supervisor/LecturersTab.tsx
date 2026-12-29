import { useState } from 'react'
import { call, useApi } from './api.ts'
import type { Lecturer } from './api.ts'
import { Loading, Message, PersonName, Search } from './parts.tsx'
import { toast } from './toast.ts'

const DETAILS = [['career_summary', 'Career summary'], ['qualifications', 'Qualifications'], ['honours_and_awards', 'Honours and awards'],
  ['memberships', 'Memberships'], ['research_clusters', 'Research clusters'], ['ongoing_research', 'Ongoing research']]
const SHOW = {
  all: 'Everyone', free: 'Has a free place', full: 'Full', away: 'Not available',
  empty: 'No papers or interests', unset: 'Workload not set',
}
const isFull = (l: Lecturer) => l.can_supervise && l.current_supervise >= l.max_supervise
const TESTS: Record<keyof typeof SHOW, (l: Lecturer) => boolean> = {
  all: () => true, free: (l) => l.available && l.can_supervise && !isFull(l), full: isFull, away: (l) => !l.available,
  empty: (l) => !l.paper_count && !l.interests, unset: (l) => !l.settings_confirmed,
}

export default function LecturersTab({ onChange }: { onChange: () => void }) {
  const { data, error, reload } = useApi<Lecturer[]>('/lecturers')
  const [search, setSearch] = useState('')
  const [department, setDepartment] = useState('')
  const [show, setShow] = useState<keyof typeof SHOW>('all')
  const [chosen, setChosen] = useState('')
  if (error) return <Message kind="error">{error}</Message>
  if (!data) return <Loading />
  const words = search.toLowerCase()
  const list = data.filter((l) => TESTS[show](l) && (!department || l.department === department)
    && `${l.name} ${l.role} ${l.interests}`.toLowerCase().includes(words))
  const person = data.find((l) => l.id === chosen)
  return (
    <>
      <div className="sv-filter">
        <Search label="Search by name or research interest" value={search} onChange={setSearch} />
        <select aria-label="Department" value={department} onChange={(e) => setDepartment(e.target.value)}>
          <option value="">All departments</option>
          {[...new Set(data.map((l) => l.department).filter(Boolean))].sort().map((d) => <option key={d}>{d}</option>)}
        </select>
        <select aria-label="Show" value={show} onChange={(e) => setShow(e.target.value as keyof typeof SHOW)}>
          {Object.entries(SHOW).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </select>
      </div>
      <div className={person ? 'sv-master open' : 'sv-master'}>
        <section className="sv-list" aria-label="Lecturers">
          <p>{list.length} of {data.length} lecturers</p>
          <ul>{list.map((l) => (
            <li key={l.id}><button aria-pressed={l.id === chosen} onClick={() => setChosen(l.id)}>
              <PersonName name={l.name}>{l.department || l.role}</PersonName>
              <span className={`sv-state ${!l.available ? 'off' : isFull(l) ? 'full' : ''}`}>
                {!l.available ? 'Away' : !l.can_supervise ? 'Co only' : `${l.current_supervise}/${l.max_supervise}`}</span>
            </button></li>))}</ul>
        </section>
        {person
          ? <Detail key={person.id} lecturer={person} onBack={() => setChosen('')} onSaved={() => { reload(); onChange() }} />
          : <section className="sv-card sv-empty"><h2>Choose a lecturer</h2><p>You will see their profile, papers and workload, and can get the code for their page.</p></section>}
      </div>
    </>
  )
}

function Load({ name, used, limit }: { name: string; used: number; limit: number }) {
  return <div><small>{name}</small><p><strong>{limit ? `${used} of ${limit}` : 'Not allowed'}</strong></p>
    <span className="track"><span className={used >= limit ? 'bar full' : 'bar'} style={{ width: `${limit ? Math.min(used / limit, 1) * 100 : 0}%` }} /></span></div>
}

function Detail({ lecturer: l, onBack, onSaved }: { lecturer: Lecturer; onBack: () => void; onSaved: () => void }) {
  const [editing, setEditing] = useState(false)
  const [asking, setAsking] = useState(false)
  const [problem, setProblem] = useState('')
  async function makeCode() {
    setAsking(false)
    try {
      await call(`/lecturers/${l.id}/code`, 'POST')
      toast('New code is ready')
      onSaved()
    } catch (e) {
      setProblem((e as Error).message)
    }
  }
  const details = DETAILS.filter(([key]) => l.profile[key])
  return (
    <article className="sv-card sv-detail">
      <button className="link sv-back" onClick={onBack}>Back to the list</button>
      <div className="sv-suggest">
        <PersonName name={l.name}>{[l.role, l.department].filter(Boolean).join(', ')}</PersonName>
        {!editing && <button onClick={() => setEditing(true)}>Edit workload</button>}
      </div>
      {problem && <Message kind="error">{problem}</Message>}
      {editing
        ? <Edit lecturer={l} onClose={(saved) => { setEditing(false); if (saved) onSaved() }} />
        : <>
            {!l.settings_confirmed && <Message kind="warning">These are default limits. Set the real workload.</Message>}
            <div className="sv-loads">
              <Load name="Supervises" used={l.current_supervise} limit={l.can_supervise ? l.max_supervise : 0} />
              <Load name="Co-supervises" used={l.current_co_supervise} limit={l.max_co_supervise} />
              <div><small>This semester</small><p><strong>{l.available ? 'Available' : 'Not available'}</strong></p></div>
            </div>
          </>}
      <h4>Code for the lecturer page</h4>
      {l.code
        ? <p><code>{l.code}</code> {asking
            ? <><button className="primary" onClick={makeCode}>Yes, replace it</button> <button onClick={() => setAsking(false)}>Cancel</button></>
            : <button className="link" onClick={() => setAsking(true)}>Make a new code</button>}
            <br /><small>{asking ? 'The present code will stop working.' : `${l.rated} topics rated. Send the code only to this lecturer.`}</small></p>
        : <p><button onClick={makeCode}>Get code</button></p>}
      <h4>Research interests</h4>
      <p>{l.interests ? l.interests.split(';').map((x) => x.trim()).filter(Boolean).join(', ') : 'Not known. The lecturer can add them on the lecturer page.'}</p>
      <h4>Papers ({l.paper_count})</h4>
      {l.recent_papers.length ? <ul>{l.recent_papers.map((p) => <li key={p.title}>{p.title}{p.year ? ` (${p.year})` : ''}</li>)}</ul> : <p>No papers are known.</p>}
      {l.paper_count > l.recent_papers.length && <small>The {l.recent_papers.length} newest are shown.</small>}
      {details.map(([key, name]) => <details key={key}><summary>{name}</summary>
        {l.profile[key].includes('; ') ? <ul>{l.profile[key].split('; ').map((x, i) => <li key={i}>{x}</li>)}</ul> : <p>{l.profile[key]}</p>}</details>)}
      {l.profile.profile_url?.startsWith('https://www.sliit.lk/') && <p className="sv-gap"><a href={l.profile.profile_url} target="_blank" rel="noreferrer">Open the SLIIT profile</a></p>}
    </article>
  )
}

function Edit({ lecturer: l, onClose }: { lecturer: Lecturer; onClose: (saved: boolean) => void }) {
  const [form, setForm] = useState({
    available: l.available, can_supervise: l.can_supervise,
    max_supervise: l.max_supervise, current_supervise: l.current_supervise - l.confirmed_here,
    max_co_supervise: l.max_co_supervise, current_co_supervise: l.current_co_supervise - l.confirmed_co_here,
    max_panels: l.max_panels, busy_slots: l.busy_slots,
  })
  const [slots, setSlots] = useState(l.busy_slots.join(', '))
  const [problem, setProblem] = useState('')
  const number = (key: 'max_supervise' | 'current_supervise' | 'max_co_supervise' | 'current_co_supervise' | 'max_panels', label: string) => (
    <label>{label}<input type="number" min="0" max="20" value={form[key]}
      onChange={(e) => setForm({ ...form, [key]: Number(e.target.value) })} /></label>
  )
  async function save() {
    try {
      await call(`/lecturers/${l.id}/settings`, 'PUT', {
        ...form, busy_slots: slots.split(',').map((s) => s.trim()).filter(Boolean) })
      toast('Workload saved')
      onClose(true)
    } catch (e) {
      setProblem((e as Error).message)
    }
  }
  return (
    <div className="sv-edit">
      <div className="sv-change">
        {number('max_supervise', 'Supervision places')}{number('current_supervise', 'Used outside this system')}
        {number('max_co_supervise', 'Co-supervision places')}{number('current_co_supervise', 'Co-supervision used outside')}
        {number('max_panels', 'Panels per stage')}
        <label>Busy times<input value={slots} placeholder="12 March 9:00" onChange={(e) => setSlots(e.target.value)} /></label>
        <label className="check"><input type="checkbox" checked={form.available} onChange={(e) => setForm({ ...form, available: e.target.checked })} />Available this semester</label>
        <label className="check"><input type="checkbox" checked={form.can_supervise} onChange={(e) => setForm({ ...form, can_supervise: e.target.checked })} />Can be a main supervisor</label>
      </div>
      {problem && <Message kind="error">{problem}</Message>}
      <div className="sv-actions"><button onClick={() => onClose(false)}>Cancel</button><button className="primary" onClick={save}>Save workload</button></div>
    </div>
  )
}
