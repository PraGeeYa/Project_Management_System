import { useState } from 'react'
import { call, useApi } from './api.ts'
import type { Project } from './api.ts'
import { Choices, Loading, Message, PersonName } from './parts.tsx'
import { toast } from './toast.ts'

type State = 'waiting' | 'returned' | 'confirmed'
const NAMES: Record<State, string> = { waiting: 'Waiting', returned: 'Sent back', confirmed: 'Confirmed' }
const stateOf = (p: Project): State => (p.confirmed ? 'confirmed' : p.status === 'returned' ? 'returned' : 'waiting')

export default function RequestsTab({ onChange }: { onChange: () => void }) {
  const { data, error, reload } = useApi<Project[]>('/projects')
  const [show, setShow] = useState<State>('waiting')
  if (error) return <Message kind="error">{error}</Message>
  if (!data) return <Loading />
  const requests = data.filter((p) => p.team).reverse()
  if (!requests.length) {
    return <section className="sv-card sv-empty"><h2>No student requests yet</h2><p>Students create an account on the login page and send their topic. It appears here.</p></section>
  }
  const count = (s: State) => requests.filter((p) => stateOf(p) === s).length
  const shown = requests.filter((p) => stateOf(p) === show)
  return (
    <>
      <Choices label="Show" value={show} onChange={setShow}
        options={(Object.keys(NAMES) as State[]).map((s) => [s, `${NAMES[s]} (${count(s)})`] as const)} />
      {!shown.length && <Message>There is nothing here.</Message>}
      {shown.map((p) => <Request key={p.id} project={p} onDone={() => { reload(); onChange() }} />)}
    </>
  )
}

function Request({ project: p, onDone }: { project: Project; onDone: () => void }) {
  const [open, setOpen] = useState(false)
  const [comment, setComment] = useState('')
  const [problem, setProblem] = useState('')

  async function sendBack() {
    try {
      await call(`/projects/${p.id}/return`, 'POST', { comment })
      toast('Sent back to the team')
      onDone()
    } catch (e) {
      setProblem((e as Error).message)
    }
  }
  return (
    <article className="sv-card">
      <h2>{p.title}</h2>
      <small>{p.team}{p.owner && `, sent by ${p.owner}`}</small>
      {p.similar.map((s) => <Message key={s.id} kind="warning">Similar to “{s.title}” (similarity {s.similarity})</Message>)}
      {p.status === 'returned' && <Message>Your comment: {p.comment}</Message>}
      <div className="sv-request">
        <div><p>{p.abstract}</p>{p.keywords && <p className="sv-gap"><small>Keywords: {p.keywords}</small></p>}</div>
        <div><h4>Team’s choices</h4><ol className="sv-ranking">{p.choices.map((c, i) => <li key={c}><PersonName name={c}>{['First', 'Second', 'Third'][i]} choice</PersonName></li>)}</ol></div>
      </div>
      {open && <div className="sv-change"><label className="wide">What should the team change?
        <input value={comment} autoFocus minLength={5} maxLength={1000} onChange={(e) => setComment(e.target.value)} /></label></div>}
      {problem && <Message kind="error">{problem}</Message>}
      {stateOf(p) === 'waiting' && <div className="sv-actions">
        <button onClick={() => setOpen(!open)}>{open ? 'Cancel' : 'Send back with a comment'}</button>
        {open ? <button className="primary" disabled={comment.trim().length < 5} onClick={sendBack}>Send back</button>
          : <button className="primary" onClick={() => { location.hash = 'allocation' }}>Allocate supervisors</button>}
      </div>}
    </article>
  )
}
