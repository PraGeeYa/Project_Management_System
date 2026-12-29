import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { featureName } from './api.ts'
import type { Explained, Level } from './api.ts'

export function Message({ kind = 'info', children }: { kind?: 'info' | 'error' | 'warning'; children: ReactNode }) {
  return <p className={`sv-message ${kind}`} role={kind === 'error' ? 'alert' : undefined}>{children}</p>
}

export function LevelTag({ level, score }: { level: Level; score: number }) {
  return <span className={`sv-level ${level}`}>{level} match, {Math.round(score)}</span>
}

/** Shows how the score was built, starting from the average lecturer. */
export function Explanation({ person }: { person: Explained }) {
  const largest = Math.max(...person.contributions.map((c) => Math.abs(c.points)), 1)
  return (
    <div className="sv-explain">
      <h4>{person.name}: how the score was made</h4>
      <p>The average lecturer scores {person.average_score} for this project. {person.name} scores {person.score}.</p>
      <ul className="sv-bars">
        {person.contributions.map((c) => (
          <li key={c.feature}>
            <span>{featureName(c.feature)}</span>
            <span className="track">
              <span className={c.points < 0 ? 'bar minus' : 'bar'} style={{ width: `${(Math.abs(c.points) / largest) * 100}%` }} />
            </span>
            <strong>{c.points > 0 ? '+' : ''}{c.points}</strong>
          </li>
        ))}
      </ul>
      <h4>Evidence</h4>
      {person.papers.length === 0 && <p>No related paper was found.</p>}
      <ul className="sv-evidence">
        {person.papers.map((p) => <li key={p.title}>{p.title}{p.year ? ` (${p.year})` : ''}</li>)}
      </ul>
    </div>
  )
}

export function Brand() {
  return (
    <a className="sv-brand" href="/" title="Home page">
      <svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true">
        <path d="M5 7 C14 7 14 21 23 21" fill="none" stroke="#1254d6" strokeWidth="2.6" />
        <circle cx="5" cy="7" r="3.6" fill="#1254d6" /><circle cx="5" cy="21" r="3.6" fill="#8fc0ff" />
        <circle cx="23" cy="7" r="3.6" fill="#8fc0ff" /><circle cx="23" cy="21" r="3.6" fill="#1254d6" />
      </svg>
      Research Projects
    </a>
  )
}

/** Grey lines in the shape of the content while it loads. */
export function Loading() {
  return <div className="sv-loading" role="status" aria-label="Loading"><span /><span /><span /></div>
}

/** A person's initials, so a face can be found quickly in a list. */
export function Avatar({ name }: { name: string }) {
  const words = name.replace(/^(Prof|Dr|Mr|Mrs|Ms)\.\s*/, '').split(/\s+/).filter((w) => /^[A-Z]/.test(w))
  const letters = (words[0]?.[0] ?? '') + (words.length > 1 ? words[words.length - 1][0] : '')
  const tone = [...name].reduce((sum, c) => sum + c.charCodeAt(0), 0) % 4
  return <span className={`sv-avatar tone${tone}`} aria-hidden="true">{letters}</span>
}

export function PersonName({ name, children }: { name: string; children?: ReactNode }) {
  return <div className="sv-person"><Avatar name={name} /><div><strong>{name}</strong>{children && <small>{children}</small>}</div></div>
}

export function Choices<T extends string>({ label, value, options, onChange }: {
  label: string; value: T; options: (readonly [T, string])[]; onChange: (value: T) => void
}) {
  return <div className="sv-stages" role="group" aria-label={label}>
    {options.map(([key, name]) => <button key={key} type="button" aria-pressed={key === value} onClick={() => onChange(key)}>{name}</button>)}</div>
}

export function Search({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return <input type="search" className="sv-search" aria-label={label} placeholder={label} value={value} onChange={(e) => onChange(e.target.value)} />
}

export function Toasts() {
  const [items, setItems] = useState<{ id: number; text: string }[]>([])
  useEffect(() => {
    let id = 0
    const add = (event: Event) => {
      const item = { id: ++id, text: (event as CustomEvent<string>).detail }
      setItems([item]) // only the newest, so it never covers much
      setTimeout(() => setItems((old) => old.filter((x) => x !== item)), 4000)
    }
    addEventListener('sv-toast', add)
    return () => removeEventListener('sv-toast', add)
  }, [])
  return <div className="sv sv-toasts" role="status">{items.map((i) => <p key={i.id}>{i.text}</p>)}</div>
}
