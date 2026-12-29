import type { ReactNode } from 'react'
import { Frame } from '../site/Frame.tsx'

const TOPICS = ['Leaf disease from photos', 'Sinhala voice typing', 'Flood warning sensors', 'Early help for students', 'Safer smart homes']
const FIELDS = ['Learning analytics', 'Computer vision', 'Network security', 'Internet of Things', 'Language technology']
const LINKS = [[0, 1], [1, 4], [2, 3], [3, 0], [4, 2], [4, 3], [1, 0]]
const y = (i: number) => 24 + i * 52
const line = ([a, b]: number[]) => `M212 ${y(a)} C320 ${y(a)} 320 ${y(b)} 428 ${y(b)}`

/** Two halves: the idea of the system in one picture, and a form. */
export function EntryPage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Frame>
      <div className="sv-login">
      <section className="sv-scene">
        <h1>{title}</h1>
        <svg className="match" viewBox="0 0 640 256" role="img" aria-label="Research topics joined by lines to the lecturers' fields that fit them">
          {LINKS.slice(1).map((l) => <path key={l.join()} d={line(l)} />)}
          <path className="on" pathLength={1} d={line(LINKS[0])} />
          {TOPICS.map((t, i) => <g key={t}><text x="198" y={y(i) + 5} textAnchor="end" className={i === 0 ? 'on' : ''}>{t}</text><circle cx="212" cy={y(i)} r="5" className={i === 0 ? 'on' : ''} /></g>)}
          {FIELDS.map((t, i) => <g key={t}><circle cx="428" cy={y(i)} r="5" className={i === 1 ? 'on' : ''} /><text x="442" y={y(i) + 5} className={i === 1 ? 'on' : ''}>{t}</text></g>)}
        </svg>
      </section>
      <main className="sv-door">{children}</main>
      </div>
    </Frame>
  )
}
