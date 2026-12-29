import { useState } from 'react'
import { useApi } from './api.ts'
import type { HistoryItem, Lecturer, Project } from './api.ts'
import { Loading, Message, Search } from './parts.tsx'

const ACTIONS: Record<string, string> = {
  'allocation: accepted': 'Confirmed supervisors', 'allocation: changed': 'Changed and confirmed supervisors',
  'allocation: undone': 'Undid the supervisors', 'allocation: re-planned': 'Repaired the supervisors',
  'request: sent': 'Sent a request', 'request: changed': 'Changed the request', 'request: sent back': 'Sent the request back',
  'lecturer: accepted': 'Accepted the team', 'lecturer: declined': 'Declined the team', 'lecturer: updated profile': 'Updated the profile',
  'account: admin added': 'Added an admin', 'account: password reset': 'Reset a password',
}
const PANEL: Record<string, string> = { accepted: 'Confirmed', changed: 'Changed and confirmed', undone: 'Undid', 're-planned': 'Repaired' }
function actionName(action: string) {
  const panel = action.match(/^panel (.+): (.+)$/)
  return panel ? `${PANEL[panel[2]] ?? panel[2]} the ${panel[1]} panel` : (ACTIONS[action] ?? action)
}

export default function HistoryTab() {
  const { data, error } = useApi<HistoryItem[]>('/history')
  const lecturers = useApi<Lecturer[]>('/lecturers').data
  const projects = useApi<Project[]>('/projects').data
  const [search, setSearch] = useState('')
  if (error) return <Message kind="error">{error}</Message>
  if (!data) return <Loading />
  if (!data.length) return <section className="sv-card sv-empty"><h2>No decisions yet</h2><p>Every confirmation, change and reason is kept here.</p></section>
  const names = (ids: string) => ids.split(' + ').filter(Boolean)
    .map((id) => lecturers?.find((l) => l.id === id)?.name ?? id).join(' and ')
  const items = data.map((h) => ({ ...h, what: actionName(h.action), project: projects?.find((p) => p.id === h.project_id)?.title ?? h.project_id }))
    .filter((h) => [h.what, h.project, h.decided_by, h.reason, names(h.final)].join(' ').toLowerCase().includes(search.toLowerCase()))
  const days = [...new Set(items.map((h) => new Date(h.time).toDateString()))]
  return (
    <>
      <div className="sv-filter"><Search label="Search projects, people and reasons" value={search} onChange={setSearch} /></div>
      {!items.length && <Message>Nothing fits this search.</Message>}
      {days.map((day) => (
        <section key={day} className="sv-card">
          <h2>{new Date(day).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</h2>
          <ul className="sv-events">{items.filter((h) => new Date(h.time).toDateString() === day).map((h) => (
            <li key={h.id}>
              <time>{new Date(h.time).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}</time>
              <div>
                <p><strong>{h.decided_by}</strong> {h.what[0].toLowerCase() + h.what.slice(1)}</p>
                {h.project && <p>{h.project}</p>}
                {h.final && <small>{names(h.final)}{h.recommended && h.recommended !== h.final && `. Before: ${names(h.recommended)}`}</small>}
                {h.reason && <small>{h.action.startsWith('account') ? h.reason : `Reason: ${h.reason}`}</small>}
              </div>
            </li>))}</ul>
        </section>))}
    </>
  )
}
