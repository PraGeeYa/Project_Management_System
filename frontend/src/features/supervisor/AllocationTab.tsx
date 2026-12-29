import { useState } from 'react'
import { call, useApi } from './api.ts'
import type { Allocation, Lecturer, Row, Summary } from './api.ts'
import { downloadFinalList } from './finalList.ts'
import { toast } from './toast.ts'
import { Explanation, LevelTag, Loading, Message, PersonName, Search, Choices } from './parts.tsx'

const MEASURES: [keyof Summary, string][] = [
  ['got_first_choice', 'Teams that got their first choice'],
  ['got_any_choice', 'Teams that got any of their choices'],
  ['projects_left_out', 'Projects left out'],
  ['total_value', 'Total match value (higher is better)'],
  ['average_supervisor_score', 'Average supervisor score'],
  ['lowest_supervisor_score', 'Lowest supervisor score'],
  ['workload_spread', 'Workload spread (lower is fairer)'],
]

export default function AllocationTab({ onChange }: { onChange: () => void }) {
  const { data, error, reload } = useApi<Allocation>('/allocation')
  const lecturers = useApi<Lecturer[]>('/lecturers')
  const [fairness, setFairness] = useState(0.3)
  const [choice, setChoice] = useState(0.5)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const [search, setSearch] = useState('')
  const [show, setShow] = useState<'all' | 'team' | 'check'>('all')

  async function act(work: () => Promise<unknown>, done: string) {
    setBusy(true)
    setProblem('')
    try {
      await work()
      toast(done)
      reload()
      lecturers.reload()
      onChange()
    } catch (e) {
      setProblem((e as Error).message)
    }
    setBusy(false)
  }

  if (error) return <Message kind="error">{error}</Message>
  if (!data) return <Loading />
  const confirmed = Object.entries(data.decisions)
  const open = data.rows.filter((r) => !data.decisions[r.project_id])
  const words = search.toLowerCase()
  const shown = open.filter((r) => (show === 'all' || (show === 'team' ? r.team : r.problem || r.supervisor?.warning))
    && [r.project_title, r.team, r.supervisor?.name, r.co_supervisor?.name].join(' ').toLowerCase().includes(words))
  const { one_by_one: before, without_choices: without, all_together: after } = data.compare

  return (
    <>
      <section className="sv-card sv-run">
        <div>
          <label htmlFor="fairness">Workload fairness: <strong>{Math.round(fairness * 100)}%</strong></label>
          <input id="fairness" type="range" min="0" max="1" step="0.1" value={fairness}
            onChange={(e) => setFairness(Number(e.target.value))} />
          <small>0% looks only at the best match. 100% spreads the work more.</small>
        </div>
        <div>
          <label htmlFor="choice">Student choice: <strong>{Math.round(choice * 100)}%</strong></label>
          <input id="choice" type="range" min="0" max="1" step="0.1" value={choice}
            onChange={(e) => setChoice(Number(e.target.value))} />
          <small>0% ignores the teams’ choices. Weak matches never get extra points.</small>
        </div>
        <button className="primary" disabled={busy} onClick={() => act(() => call('/allocation/run', 'POST', { fairness, student_choice: choice }), 'Recommendations are ready')}>
          {busy ? 'Working…' : 'Recommend for all open projects'}
        </button>
      </section>
      {problem && <Message kind="error">{problem}</Message>}

      {before && after && open.length > 0 && (
        <details className="sv-card">
          <summary>Compare with choosing one by one</summary>
          <div className="sv-scroll"><table>
            <thead><tr><th>Measure</th><th>One by one (average of 50 orders)</th>{without && <th>Together, student choices ignored</th>}<th>All together</th></tr></thead>
            <tbody>{MEASURES.filter(([key]) => after.teams_with_choices || !key.startsWith('got_')).map(([key, label]) => (
              <tr key={key}><td>{label}</td><td>{before[key]}</td>{without && <td>{without[key]}</td>}<td><strong>{after[key]}</strong></td></tr>
            ))}</tbody>
          </table></div>
        </details>
      )}

      {open.length === 0 && confirmed.length === 0 && (
        <Message>No recommendations yet. Press the button above to start.</Message>
      )}
      {open.length > 0 && <div className="sv-filter">
        <Search label="Search projects, teams and lecturers" value={search} onChange={setSearch} />
        <Choices label="Show" value={show} onChange={setShow} options={[['all', `All (${open.length})`], ['team', 'Student requests'], ['check', 'Check by hand']]} />
      </div>}
      {open.length > 0 && shown.length === 0 && <Message>No recommendation fits this search.</Message>}
      {shown.map((row) => (
        <ProjectCard key={row.project_id} row={row} lecturers={lecturers.data ?? []} busy={busy}
          onConfirm={(body) => act(() => call(`/projects/${row.project_id}/decision`, 'POST', body), 'Team confirmed')} />
      ))}

      {confirmed.length > 0 && (
        <section className="sv-card">
          <div className="sv-suggest"><h2>Confirmed ({confirmed.length})</h2>
            <button onClick={() => downloadFinalList().catch((e: Error) => setProblem(e.message))}>Download final list (CSV)</button></div>
          <div className="sv-scroll"><table>
            <thead><tr><th>Project</th><th>Supervisor</th><th>Co-supervisor</th><th>Note</th><th>Lecturers’ answers</th><th></th></tr></thead>
            <tbody>{confirmed.map(([id, d]) => (
              <tr key={id}>
                <td>{d.project_title}</td><td>{d.supervisor}</td><td>{d.co_supervisor}</td>
                <td>{d.changed ? `Changed: ${d.reason}` : 'As recommended'}</td>
                <td>{d.answers.map((a, i) => <div key={i}>{i ? 'Co-supervisor' : 'Supervisor'}: {a.answer === 'declined'
                  ? <strong>declined ({a.reason}). Use the Repair tab.</strong> : a.answer}</div>)}</td>
                <td><button disabled={busy} aria-label={`Undo ${d.project_title}`}
                  onClick={() => act(() => call(`/projects/${id}/decision`, 'DELETE'), 'Confirmation undone')}>Undo</button></td>
              </tr>
            ))}</tbody>
          </table></div>
        </section>
      )}
    </>
  )
}

function ProjectCard({ row, lecturers, busy, onConfirm }: {
  row: Row
  lecturers: Lecturer[]
  busy: boolean
  onConfirm: (body: object) => void
}) {
  const [details, setDetails] = useState(false)
  const [changing, setChanging] = useState(false)
  const [supervisor, setSupervisor] = useState(row.supervisor?.id ?? '')
  const [coSupervisor, setCoSupervisor] = useState(row.co_supervisor?.id ?? '')
  const [reason, setReason] = useState('')
  const [asked, setAsked] = useState('')
  const [answer, setAnswer] = useState('')
  const { supervisor: s, co_supervisor: c } = row

  async function whyNot(id: string) {
    setAsked(id)
    if (!id) return setAnswer('')
    setAnswer('Checking…')
    try {
      setAnswer((await call<{ text: string }>(`/projects/${row.project_id}/why-not/${id}`)).text)
    } catch (e) {
      setAnswer((e as Error).message)
    }
  }

  const options = lecturers.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)
  return (
    <article className="sv-card">
      <header className="sv-project">
        <h2>{row.project_title}</h2>
        <p className="sv-topics">{row.topics.slice(0, 7).map((t) => <span key={t}>{t}</span>)}</p>
        {row.team && <p>{row.team} chose: {row.choices.map((c, i) => `${i + 1}. ${c.name}`).join(', ')}
          {s && (row.choice_number ? ` (gets choice ${row.choice_number})` : ' (none of these is recommended)')}</p>}
      </header>
      {row.problem && <Message kind="error">{row.problem}</Message>}
      {s && c && (
        <>
          {s.warning && <Message kind="warning">{s.warning}</Message>}
          <div className="sv-pair">
            <div>
              <PersonName name={s.name}>Supervisor</PersonName>
              <LevelTag level={s.level} score={s.score} />
              <p>{s.reasons.length ? `Because ${s.reasons.join(', and ')}.` : 'No strong reason was found.'}</p>
            </div>
            <div>
              <PersonName name={c.name}>Co-supervisor</PersonName>
              <LevelTag level={c.level} score={c.score} />
              <p>{c.name} {c.gap_reason}.</p>
            </div>
          </div>
          {details && <div className="sv-pair"><Explanation person={s} /><Explanation person={c} /></div>}
        </>
      )}

      <div className="sv-whynot">
        <label>Why not another supervisor?{' '}
          <select value={asked} onChange={(e) => whyNot(e.target.value)}>
            <option value="">Choose a lecturer</option>{options}
          </select>
        </label>
        {row.better_matches?.map((b) => (
          <button key={b.id} className="link" onClick={() => whyNot(b.id)}>{b.name} scored higher. Why not?</button>
        ))}
        {answer && <p aria-live="polite">{answer}</p>}
      </div>

      {changing && (
        <div className="sv-change">
          <label>Supervisor<select value={supervisor} onChange={(e) => setSupervisor(e.target.value)}>
            <option value="">Choose</option>{options}</select></label>
          <label>Co-supervisor<select value={coSupervisor} onChange={(e) => setCoSupervisor(e.target.value)}>
            <option value="">Choose</option>{options}</select></label>
          <label className="wide">Reason for the change<input value={reason} maxLength={1000}
            onChange={(e) => setReason(e.target.value)} /></label>
        </div>
      )}
      <footer className="sv-actions">
        {s && <button onClick={() => setDetails(!details)} aria-expanded={details}>{details ? 'Hide details' : 'Show details'}</button>}
        <button onClick={() => setChanging(!changing)}>{changing ? 'Cancel change' : 'Change'}</button>
        {changing
          ? <button className="primary" disabled={busy || !supervisor || !coSupervisor || !reason.trim()}
              onClick={() => onConfirm({ supervisor_id: supervisor, co_supervisor_id: coSupervisor, reason })}>Confirm change</button>
          : s && c && <button className="primary" disabled={busy}
              onClick={() => onConfirm({ supervisor_id: s.id, co_supervisor_id: c.id })}>Confirm</button>}
      </footer>
    </article>
  )
}
