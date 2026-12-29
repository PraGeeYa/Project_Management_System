import { useApi } from './api.ts'
import type { Lecturer, Overview } from './api.ts'
import { Message } from './parts.tsx'

/** Start page of the coordinator: what to do next, progress and workload. */
export default function OverviewTab({ overview: o, onOpen }: { overview: Overview; onOpen: (page: string) => void }) {
  const lecturers = useApi<Lecturer[]>('/lecturers')
  const open = o.projects - o.confirmed
  const tasks: [string, string, string][] = []
  if (o.broken) tasks.push([`${o.broken} confirmed ${o.broken === 1 ? 'team has' : 'teams have'} lost a supervisor or co-supervisor`, 'Repair the plan', 'repair'])
  if (o.waiting) tasks.push([`${o.waiting} student ${o.waiting === 1 ? 'request is' : 'requests are'} waiting for you`, 'Read requests', 'requests'])
  if (open) tasks.push([`${open} ${open === 1 ? 'project needs' : 'projects need'} supervisors`, 'Allocate supervisors', 'allocation'])
  const stage = o.stages.find((s) => o.panels[s] < o.confirmed)
  if (stage) tasks.push([`${o.confirmed - o.panels[stage]} ${stage} ${o.confirmed - o.panels[stage] === 1 ? 'panel is' : 'panels are'} not confirmed`, 'Choose panels', 'panels'])
  if (o.messages) tasks.push([`${o.messages} ${o.messages === 1 ? 'message' : 'messages'} from the Contact page`, 'Read messages', 'messages'])
  if (o.settings_missing) tasks.push([`${o.settings_missing} lecturers still use the default workload limits`, 'Set workloads', 'lecturers'])

  const progress: [string, number, number][] = [['Supervisors', o.confirmed, o.projects],
    ...o.stages.map((s): [string, number, number] => [`${s} panels`, o.panels[s], o.projects])]
  const load = (l: Lecturer) => l.current_supervise + l.current_co_supervise
  const busy = (lecturers.data ?? []).filter((l) => load(l) > 0).sort((a, b) => load(b) - load(a)).slice(0, 8)
  const most = Math.max(...busy.map(load), 1)
  return (
    <>
      <section className="sv-card">
        <h2>What needs you now</h2>
        {tasks.length
          ? <ul className="sv-tasks">{tasks.map(([text, action, page]) => <li key={page}><span>{text}</span><button onClick={() => onOpen(page)}>{action}</button></li>)}</ul>
          : <p className="sv-gap">{o.projects ? 'Everything is confirmed.' : 'There are no projects yet. Students can now create accounts and send their topics.'}</p>}
      </section>
      <div className="sv-split">
        <section className="sv-card">
          <h2>Progress</h2>
          <p><small>Confirmed, out of all {o.projects} projects</small></p>
          <ul className="sv-bars">{progress.map(([name, done, all]) => (
            <li key={name}><span>{name}</span><span className="track"><span className="bar" style={{ width: `${all ? (done / all) * 100 : 0}%` }} /></span><strong>{done} of {all}</strong></li>))}</ul>
        </section>
        <section className="sv-card">
          <h2>Teams for each lecturer</h2>
          <p><small>Supervising and co-supervising, busiest first</small></p>
          {lecturers.error && <Message kind="error">{lecturers.error}</Message>}
          {lecturers.data && !busy.length && <p className="sv-gap">No lecturer has a team yet.</p>}
          <ul className="sv-bars">{busy.map((l) => (
            <li key={l.id} title={`Supervises ${l.current_supervise} of ${l.max_supervise}, co-supervises ${l.current_co_supervise} of ${l.max_co_supervise}`}>
              <span>{l.name}</span><span className="track"><span className="bar" style={{ width: `${(load(l) / most) * 100}%` }} /></span><strong>{load(l)}</strong></li>))}</ul>
        </section>
      </div>
      <p><small>{o.lecturers} lecturers and {o.papers} papers. Data is saved in {o.database}.</small></p>
    </>
  )
}
