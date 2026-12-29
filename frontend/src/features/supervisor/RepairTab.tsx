import { useState } from 'react'
import { call, useApi } from './api.ts'
import type { Lecturer, RepairPlan, RepairSummary } from './api.ts'
import { toast } from './toast.ts'
import { LevelTag, Message, PersonName } from './parts.tsx'

const MEASURES: [keyof RepairSummary, string][] = [
  ['teams_left_out', 'Teams without supervisors'],
  ['other_teams_moved', 'Other teams that must move'],
  ['examiners_lost', 'Examiner places lost'],
  ['broken_teams_score', 'Match score of the new supervisors'],
  ['total_value', 'Total match value'],
]

export default function RepairTab({ stages, broken, onChange }: { stages: string[]; broken: number; onChange: () => void }) {
  const lecturers = useApi<Lecturer[]>('/lecturers')
  const [leaving, setLeaving] = useState<string[]>([])
  const [stage, setStage] = useState(stages[0])
  const [stability, setStability] = useState(0.5)
  const [plan, setPlan] = useState<RepairPlan | null>(null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const [done, setDone] = useState(false)

  // A plan that no longer fits the settings above must not be applied
  function change(work: () => void) {
    work()
    setPlan(null)
    setDone(false)
  }
  async function act(work: () => Promise<void>) {
    setBusy(true)
    setProblem('')
    try {
      await work()
    } catch (e) {
      setProblem((e as Error).message)
    }
    setBusy(false)
  }
  const make = () => act(async () => {
    setDone(false)
    setPlan(await call<RepairPlan>('/repair/run', 'POST', { leaving, from_stage: stage, stability }))
  })
  const apply = () => act(async () => {
    await call('/repair/apply', 'POST')
    setPlan(null)
    setLeaving([])
    setDone(true)
    toast('The repair is saved')
    lecturers.reload()
    onChange()
  })

  const busyPeople = lecturers.data?.filter((l) => l.confirmed_here + l.confirmed_co_here > 0 && !leaving.includes(l.id)) ?? []
  const name = (id: string) => lecturers.data?.find((l) => l.id === id)?.name ?? id
  const incomplete = plan && (plan.rows.some((r) => r.problem) || plan.panel_rows.some((r) => r.missing))
  return (
    <>
      <section className="sv-card">
        <h2>Repair the plan when something changes</h2>
        <p className="sv-gap">Use this when a lecturer goes on leave, declines a team or has fewer places. The system repairs supervisors,
          co-supervisors and panels together, and moves as few other teams as possible.</p>
        {broken > 0 && <Message kind="warning">{broken} confirmed {broken === 1 ? 'team needs' : 'teams need'} a repair now.</Message>}
        <div className="sv-change">
          <label>Who is leaving?
            <select value="" onChange={(e) => change(() => setLeaving([...leaving, e.target.value]))}>
              <option value="">{leaving.length ? 'Add another lecturer' : 'Choose a lecturer (optional)'}</option>
              {busyPeople.map((l) => <option key={l.id} value={l.id}>{l.name} ({l.confirmed_here + l.confirmed_co_here} teams)</option>)}
            </select></label>
          <label>Next evaluation
            <select value={stage} onChange={(e) => change(() => setStage(e.target.value))}>
              {stages.map((s) => <option key={s}>{s}</option>)}
            </select><small>Panels before this one stay the same.</small></label>
          <label>Stability: {Math.round(stability * 100)}%
            <input type="range" min="0" max="1" step="0.1" value={stability} onChange={(e) => change(() => setStability(Number(e.target.value)))} />
            <small>Higher moves fewer teams. Lower looks for better matches.</small></label>
        </div>
        {leaving.length > 0 && <p className="sv-topics">Leaving: {leaving.map((id) => (
          <button key={id} aria-label={`Remove ${name(id)}`} onClick={() => change(() => setLeaving(leaving.filter((x) => x !== id)))}>{name(id)} ✕</button>))}</p>}
        <div className="sv-actions"><button className="primary" disabled={busy || (!leaving.length && !broken)} onClick={make}>{busy && !plan ? 'Working…' : 'Make a repair plan'}</button></div>
      </section>
      {problem && <Message kind="error">{problem}</Message>}
      {done && <Message>The repair is saved. New lecturers can now accept their teams.</Message>}

      {plan && (
        <>
          <section className="sv-card">
            <h2>The plan</h2>
            {plan.rows.length === 0 && plan.panel_rows.length === 0 && <p>Nothing has to change.</p>}
            <div className="sv-scroll"><table>
              <thead><tr><th>Measure</th><th>Change only the broken teams</th><th>This plan</th><th>Allocate everything again</th></tr></thead>
              <tbody>{MEASURES.map(([key, label]) => (
                <tr key={key}><td>{label}</td><td>{plan.compare.patch_only[key]}</td><td><strong>{plan.compare.ours[key]}</strong></td><td>{plan.compare.from_zero[key]}</td></tr>
              ))}</tbody>
            </table></div>
          </section>
          {plan.rows.map((r) => (
            <article key={r.project_id} className="sv-card">
              <h2>{r.project_title}</h2>
              <small>{[r.team, r.forced ? 'Must change' : 'Moved to help the whole plan'].filter(Boolean).join('. ')}</small>
              {r.why.map((w) => <p key={w} className="sv-gap">{w}</p>)}
              {r.problem && <Message kind="error">{r.problem}</Message>}
              {r.new && <div className="sv-pair">{r.new.map((p, i) => (
                <div key={i}>
                  <PersonName name={p.name}>{i ? 'Co-supervisor' : 'Supervisor'}</PersonName>
                  {p.id === r.old[i].id ? <p>No change</p> : <>
                    <p>Before: {r.old[i].name}</p>
                    <LevelTag level={p.level} score={p.score} />
                    {p.reasons && p.reasons.length > 0 && <p>Because {p.reasons.join(', and ')}.</p>}
                    {p.adds && p.adds.length > 0 && <p>Adds {p.adds.join(', ')}.</p>}
                    {p.warning && <Message kind="warning">{p.warning}</Message>}
                  </>}
                </div>))}</div>}
              {r.examiners_lost && r.examiners_lost.length > 0 && <p className="sv-gap">These examiners must be replaced: {r.examiners_lost.join(', ')}.</p>}
            </article>
          ))}
          {plan.panel_rows.length > 0 && <section className="sv-card">
            <h2>Panels that change ({plan.panel_rows.length})</h2>
            <div className="sv-scroll"><table>
              <thead><tr><th>Evaluation</th><th>Project</th><th>Leaves the panel</th><th>Joins the panel</th></tr></thead>
              <tbody>{plan.panel_rows.map((r) => <tr key={r.stage + r.project_title}><td>{r.stage}</td><td>{r.project_title}</td>
                <td>{r.removed.join(', ')}</td><td>{r.added.join(', ')}{r.missing > 0 && <strong> {r.missing} still missing</strong>}</td></tr>)}</tbody>
            </table></div>
          </section>}
          {incomplete
            ? <Message kind="error">This plan cannot be saved, because a team or a panel does not have enough people. Add places in the Lecturers tab, then make a new plan.</Message>
            : (plan.rows.length > 0 || plan.panel_rows.length > 0) && <div className="sv-actions"><button className="primary" disabled={busy} onClick={apply}>Accept the whole plan</button></div>}
        </>
      )}
    </>
  )
}
