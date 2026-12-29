import { useState } from 'react'
import { PARTS } from './components.ts'
import { useAccount } from './hooks.ts'
import { Link } from './Link.tsx'

// An example, not real data: which fields fit which topic, best first
const TOPICS: [string, number[], string][] = [
  ['Leaf disease from photos', [1, 3], 'Needs image recognition first, and knowledge of field sensors second.'],
  ['Sinhala voice typing', [4, 0], 'Needs language and speech research, and testing with learners.'],
  ['Flood warning sensors', [3, 2], 'Needs sensor networks, and a safe way to send the alerts.'],
  ['Early help for students', [0, 4], 'Needs learning data, and a way to read written reflections.'],
  ['Safer smart homes', [2, 3], 'Needs network security, and knowledge of small home devices.'],
]
const FIELDS = ['Learning analytics', 'Computer vision', 'Network security', 'Internet of Things', 'Language technology']
const y = (i: number) => 30 + i * 60

function MatchDemo() {
  const [chosen, setChosen] = useState(0)
  const [, fits, why] = TOPICS[chosen]
  return (
    <section className="glass demo" aria-label="Example of matching">
      <p>Choose a topic to see which experts it needs.</p>
      <div className="demo-board">
        <div className="demo-topics" role="group" aria-label="Topics">{TOPICS.map(([name], i) => (
          <button key={name} aria-pressed={i === chosen} onClick={() => setChosen(i)}>{name}</button>))}</div>
        <svg viewBox="0 0 200 300" preserveAspectRatio="none" aria-hidden="true">
          {TOPICS.flatMap(([, f], t) => f.map((to) => <path key={`${t}-${to}`} d={`M0 ${y(t)} C100 ${y(t)} 100 ${y(to)} 200 ${y(to)}`} />))}
          {fits.map((to, rank) => <path key={`${chosen}-${to}`} pathLength={1} className={rank ? 'second' : 'first'} d={`M0 ${y(chosen)} C100 ${y(chosen)} 100 ${y(to)} 200 ${y(to)}`} />)}
        </svg>
        <ul className="demo-fields">{FIELDS.map((name, i) => (
          <li key={name} className={fits[0] === i ? 'first' : fits[1] === i ? 'second' : ''}>{name}{fits.includes(i) && <small>{fits[0] === i ? 'Supervisor' : 'Co-supervisor'}</small>}</li>))}</ul>
      </div>
      <p aria-live="polite" className="demo-why">{why}</p>
    </section>
  )
}

export default function HomePage() {
  const account = useAccount()
  return (
    <>
      <div className="hero">
        <div className="liquid" aria-hidden="true"><i /><i /><i /></div>
        <div className="hero-text">
          <h1>Your research project deserves the right people</h1>
          <p>Send your topic and see which lecturers fit it, with a clear reason for every match.</p>
          <div className="hero-actions">
            <a className="button main" href={account.to}>{account.signedIn ? 'Open my dashboard' : 'Find my supervisor'}</a>
            <Link className="button" to="/about">About the project</Link>
          </div>
        </div>
        <MatchDemo />
      </div>

      <section className="band">
        <h2>One project, four parts</h2>
        <p className="lead">The system follows a team through the whole year. Supervisors and panels is ready now. The other parts are being built.</p>
        <ol className="journey">{PARTS.map((p) => (
          <li key={p.path}><Link to={p.path} className={p.open ? 'glass ready' : 'glass'}>
            <strong>{p.name}</strong><span>{p.short}</span><small>{p.open ? 'Ready to use' : 'Being built'}</small></Link></li>))}</ol>
      </section>

      <section className="band two">
        <div>
          <h2>A reason for every match</h2>
          <p className="lead">You never get only a name. The system shows what the lecturer has published about your topic, and what a co-supervisor adds.</p>
          <p className="lead">If someone was not chosen, the coordinator can ask why. The system checks the answer by working out the plan again.</p>
        </div>
        <figure className="glass sample">
          <figcaption>Example of a recommendation</figcaption>
          <h3>Detecting tomato leaf disease with a mobile app</h3>
          <dl>
            <div><dt>Supervisor</dt><dd>Computer vision lecturer</dd><dd>One paper is very close to this topic, and the work is recent.</dd></div>
            <div><dt>Co-supervisor</dt><dd>Smart farming lecturer</dd><dd>Adds knowledge of agriculture and field work.</dd></div>
          </dl>
        </figure>
      </section>

      <section className="band">
        <h2>Made for three kinds of people</h2>
        <div className="roles">
          <div className="glass"><h3>Students</h3><p>Describe your topic, compare supervisors, choose your top three, and follow your request.</p><a href="/login.html">Create a student account</a></div>
          <div className="glass"><h3>Coordinators</h3><p>Plan supervisors and panels for every team together, then confirm or change each one.</p><a href="/login.html">Sign in as coordinator</a></div>
          <div className="glass"><h3>Lecturers</h3><p>Accept teams that fit your research, set how many you can guide, and keep your interests up to date.</p><a href="/lecturer.html">Open the lecturer page</a></div>
        </div>
      </section>
    </>
  )
}
