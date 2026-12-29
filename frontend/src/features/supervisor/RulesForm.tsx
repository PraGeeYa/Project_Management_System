import { useState } from 'react'
import { call } from './api.ts'
import type { Project } from './api.ts'
import { Message } from './parts.tsx'
import { toast } from './toast.ts'

/** Department rule and evaluation times of one project. */
export default function RulesForm({ project, departments, stages, onSaved }: {
  project: Project; departments: string[]; stages: string[]; onSaved: () => void
}) {
  const [chosen, setChosen] = useState(project.departments)
  const [slots, setSlots] = useState(project.slots)
  const [problem, setProblem] = useState('')
  async function save() {
    setProblem('')
    try {
      await call(`/projects/${project.id}/rules`, 'PUT', { departments: chosen, slots })
      toast('Rules saved')
      onSaved()
    } catch (e) {
      setProblem((e as Error).message)
    }
  }
  return (
    <div className="sv-rules">
      <fieldset><legend>Departments that may supervise</legend>
        {departments.map((d) => <label key={d} className="check"><input type="checkbox" checked={chosen.includes(d)}
          onChange={() => setChosen(chosen.includes(d) ? chosen.filter((x) => x !== d) : [...chosen, d])} />{d}</label>)}
        <small>Leave all empty to allow every department.</small></fieldset>
      <div className="sv-change">{stages.map((s) => <label key={s}>{s} time<input value={slots[s] ?? ''} maxLength={50} placeholder="12 March 9:00"
        onChange={(e) => setSlots({ ...slots, [s]: e.target.value })} /></label>)}</div>
      <small>Write the same time in the same way for every project, so the system can find clashes.</small>
      {problem && <Message kind="error">{problem}</Message>}
      <div className="sv-actions"><button className="primary" onClick={save}>Save rules</button></div>
    </div>
  )
}
