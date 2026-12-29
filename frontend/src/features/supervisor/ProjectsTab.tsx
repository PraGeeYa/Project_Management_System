import { useState } from 'react'
import type { FormEvent } from 'react'
import { call, useApi } from './api.ts'
import type { Match, Project } from './api.ts'
import { LevelTag, Loading, Message, PersonName, Search } from './parts.tsx'
import RulesForm from './RulesForm.tsx'
import { toast } from './toast.ts'

const EMPTY = { title: '', keywords: '', abstract: '' }
const stateOf = (p: Project) => (p.confirmed ? 'Confirmed' : p.status === 'returned' ? 'Sent back' : 'Open')

export default function ProjectsTab({ onChange, departments, stages }: {
  onChange: () => void; departments: string[]; stages: string[]
}) {
  const { data, error, reload } = useApi<Project[]>('/projects')
  const [search, setSearch] = useState('')
  const [chosen, setChosen] = useState('')
  const changed = () => { reload(); onChange() }

  if (error) return <Message kind="error">{error}</Message>
  if (!data) return <Loading />
  const list = data.filter((p) => `${p.title} ${p.team} ${p.keywords}`.toLowerCase().includes(search.toLowerCase()))
  const project = data.find((p) => p.id === chosen)
  return (
    <>
      <div className="sv-filter">
        <Search label="Search by title, team or keyword" value={search} onChange={setSearch} />
        <button className="primary" onClick={() => setChosen('new')}>Add a project</button>
      </div>
      <div className={chosen ? 'sv-master open' : 'sv-master'}>
        <section className="sv-list" aria-label="Projects">
          <p>{list.length} of {data.length} projects</p>
          <ul>{list.map((p) => (
            <li key={p.id}><button aria-pressed={p.id === chosen} onClick={() => setChosen(p.id)}>
              <span><strong>{p.title}</strong><small>{p.team || 'Added by an admin'}</small></span>
              <span className={`sv-state ${p.confirmed ? 'done' : p.status === 'returned' ? 'full' : ''}`}>{stateOf(p)}</span>
            </button></li>))}</ul>
        </section>
        {chosen === 'new' ? <NewProject onBack={() => setChosen('')} onAdded={(id) => { setChosen(id); changed() }} />
          : project ? <article key={project.id} className="sv-card sv-detail">
              <button className="link sv-back" onClick={() => setChosen('')}>Back to the list</button>
              <h2>{project.title}</h2>
              <small>{[project.team, stateOf(project), project.keywords].filter(Boolean).join('. ')}</small>
              <p className="sv-gap">{project.abstract}</p>
              <details><summary>Department rule and evaluation times</summary>
                <RulesForm project={project} departments={departments} stages={stages} onSaved={changed} /></details>
              <h4>Best lecturers for this project</h4>
              <Ranking key={project.departments.join()} id={project.id} />
            </article>
          : <section className="sv-card sv-empty"><h2>Choose a project</h2><p>You will see its rules, evaluation times and the best lecturers for it.</p></section>}
      </div>
    </>
  )
}

function NewProject({ onBack, onAdded }: { onBack: () => void; onAdded: (id: string) => void }) {
  const [form, setForm] = useState(EMPTY)
  const [problem, setProblem] = useState('')
  async function add(event: FormEvent) {
    event.preventDefault()
    setProblem('')
    try {
      const project = await call<Project>('/projects', 'POST', form)
      toast('Project added')
      onAdded(project.id)
    } catch (e) {
      setProblem((e as Error).message)
    }
  }
  return (
    <form className="sv-card sv-form" onSubmit={add}>
      <h2>Add a project</h2>
      <label>Title<input required autoFocus minLength={5} maxLength={300} value={form.title}
        onChange={(e) => setForm({ ...form, title: e.target.value })} /></label>
      <label>Keywords<input maxLength={500} value={form.keywords} placeholder="machine learning, health"
        onChange={(e) => setForm({ ...form, keywords: e.target.value })} /></label>
      <label>Abstract<textarea required minLength={20} maxLength={5000} rows={7} value={form.abstract}
        onChange={(e) => setForm({ ...form, abstract: e.target.value })} /></label>
      {problem && <Message kind="error">{problem}</Message>}
      <div className="sv-actions"><button type="button" onClick={onBack}>Cancel</button><button className="primary">Add project</button></div>
    </form>
  )
}

function Ranking({ id }: { id: string }) {
  const { data, error } = useApi<Match[]>(`/projects/${id}/matches`)
  const [all, setAll] = useState(false)
  if (error) return <Message kind="error">{error}</Message>
  if (!data) return <Loading />
  return (
    <>
      <ol className="sv-ranking">{data.slice(0, all ? 20 : 6).map((m) => (
        <li key={m.id}>
          <PersonName name={m.name}>{m.covered_topics.length ? `Knows ${m.covered_topics.join(', ')}` : 'No shared topic'}</PersonName>
          <div><LevelTag level={m.level} score={m.score} />{m.blocked_because.length > 0 && <small>Cannot supervise: {m.blocked_because.join('; ')}</small>}</div>
        </li>))}</ol>
      {!all && data.length > 6 && <button className="link" onClick={() => setAll(true)}>Show more lecturers</button>}
    </>
  )
}
