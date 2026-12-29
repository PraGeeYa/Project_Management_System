import { useState } from 'react'
import { call, useApi } from './api.ts'
import type { Lecturer, PanelRow, Panels, Project } from './api.ts'
import { LevelTag, Loading, Message, PersonName } from './parts.tsx'
import { toast } from './toast.ts'

export default function PanelsTab({ stages }: { stages: string[] }) {
  const [stage, setStage] = useState(stages[0])
  return (
    <>
      <div className="sv-stages" role="group" aria-label="Evaluation stage">
        {stages.map((s) => <button key={s} aria-pressed={s === stage} onClick={() => setStage(s)}>{s}</button>)}
      </div>
      <Stage key={stage} stage={stage} />
    </>
  )
}

function Stage({ stage }: { stage: string }) {
  const path = `/panels/${encodeURIComponent(stage)}`
  const { data, error, reload } = useApi<Panels>(path)
  const projects = useApi<Project[]>('/projects')
  const lecturers = useApi<Lecturer[]>('/lecturers')
  const [size, setSize] = useState(2)
  const [mix, setMix] = useState(true)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')

  async function act(work: () => Promise<unknown>, done: string) {
    setBusy(true)
    setProblem('')
    try {
      await work()
      toast(done)
      reload()
    } catch (e) {
      setProblem((e as Error).message)
    }
    setBusy(false)
  }

  if (error) return <Message kind="error">{error}</Message>
  if (!data) return <Loading />
  if (!data.ready) return <Message>Confirm at least one supervisor and co-supervisor first, in the Allocation tab.</Message>
  const title = (id: string) => projects.data?.find((p) => p.id === id)?.title ?? id
  const confirmed = Object.entries(data.decisions)

  return (
    <>
      <section className="sv-card sv-run">
        <label>Members in each panel{' '}
          <select value={size} onChange={(e) => setSize(Number(e.target.value))}>
            {[1, 2, 3, 4].map((n) => <option key={n}>{n}</option>)}
          </select>
        </label>
        <label className="check"><input type="checkbox" checked={mix} onChange={(e) => setMix(e.target.checked)} />At least one member from another department</label>
        <button className="primary" disabled={busy} onClick={() => act(() => call(`${path}/run`, 'POST', { size, mix_departments: mix }), 'Panels are ready')}>
          {busy ? 'Working…' : `Recommend ${stage} panels`}
        </button>
      </section>
      {problem && <Message kind="error">{problem}</Message>}
      {data.rows.filter((r) => !data.decisions[r.project_id]).map((row) => (
        <PanelCard key={row.project_id + row.members.map((m) => m.id).join()} row={row} lecturers={lecturers.data ?? []} busy={busy}
          onConfirm={(body) => act(() => call(`${path}/${row.project_id}/decision`, 'POST', body), 'Panel confirmed')} />
      ))}
      {confirmed.length > 0 && (
        <section className="sv-card">
          <h2>Confirmed {stage} panels ({confirmed.length})</h2>
          <div className="sv-scroll"><table>
            <thead><tr><th>Project</th><th>Panel</th><th>Note</th><th></th></tr></thead>
            <tbody>{confirmed.map(([id, d]) => (
              <tr key={id}><td>{title(id)}</td><td>{d.members.join(', ')}</td>
                <td>{d.changed ? `Changed: ${d.reason}` : 'Accepted'}</td>
                <td><button disabled={busy} aria-label={`Undo ${title(id)}`}
                  onClick={() => act(() => call(`${path}/${id}/decision`, 'DELETE'), 'Confirmation undone')}>Undo</button></td></tr>
            ))}</tbody>
          </table></div>
        </section>
      )}
    </>
  )
}

function PanelCard({ row, lecturers, busy, onConfirm }: {
  row: PanelRow; lecturers: Lecturer[]; busy: boolean; onConfirm: (body: object) => void
}) {
  const [changing, setChanging] = useState(false)
  const [members, setMembers] = useState(row.members.map((m) => m.id))
  const [reason, setReason] = useState('')
  const toggle = (id: string) =>
    setMembers(members.includes(id) ? members.filter((m) => m !== id) : [...members, id])
  return (
    <article className="sv-card">
      <header className="sv-project"><h2>{row.project_title}</h2><p>{row.slot ? `Time: ${row.slot}` : 'No time set, so clashes are not checked. Set it in the Projects tab.'}</p></header>
      {row.problem && <Message kind="warning">{row.problem}</Message>}
      <div className="sv-pair">
        {row.members.map((m) => (
          <div key={m.id}><PersonName name={m.name}>{[m.role, m.department].filter(Boolean).join(', ')}</PersonName><LevelTag level={m.level} score={m.score} /><p>Chosen: {m.reason}.</p></div>
        ))}
      </div>
      <details><summary>Who was not allowed, and why ({row.excluded.length})</summary>
        <ul>{row.excluded.map((e) => <li key={e.name}><strong>{e.name}</strong>: {e.because.join('; ')}</li>)}</ul>
      </details>
      {changing && (
        <div className="sv-change">
          <fieldset className="wide"><legend>Panel members</legend>
            {lecturers.map((l) => <label key={l.id} className="check">
              <input type="checkbox" checked={members.includes(l.id)} onChange={() => toggle(l.id)} />{l.name}</label>)}
          </fieldset>
          <label className="wide">Reason for the change<input value={reason} maxLength={1000} onChange={(e) => setReason(e.target.value)} /></label>
        </div>
      )}
      <footer className="sv-actions">
        <button onClick={() => setChanging(!changing)}>{changing ? 'Cancel change' : 'Change'}</button>
        <button className="primary" disabled={busy || (changing ? !reason.trim() || !members.length : !row.members.length)}
          onClick={() => onConfirm(changing ? { member_ids: members, reason } : { member_ids: row.members.map((m) => m.id) })}>
          {changing ? 'Confirm change' : 'Confirm'}</button>
      </footer>
    </article>
  )
}
