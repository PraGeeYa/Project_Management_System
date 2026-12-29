import { useState } from 'react'
import type { FormEvent } from 'react'
import { call } from '../supervisor/api.ts'
import { Avatar, Message } from '../supervisor/parts.tsx'
import { PARTS } from './components.ts'
import type { Part } from './components.ts'
import { Link } from './Link.tsx'

export function PartPage({ part: p }: { part: Part }) {
  const others = PARTS.filter((x) => x !== p)
  return (
    <>
      <header className="page-head"><h1>{p.name}</h1><p>{p.about}</p></header>
      <div className="part">
        <section className="glass">
          <h2>{p.open ? 'What you can do' : 'What it will do'}</h2>
          <ul className="ticks">{p.will.map((w) => <li key={w}>{w}</li>)}</ul>
        </section>
        <aside className={p.open ? 'glass ready' : 'glass'}>
          <h2>{p.open ? 'Ready to use' : 'Being built'}</h2>
          <p>{p.open ? 'Sign in as a student or coordinator to use this part.' : 'This part is not open yet. Come back later to try it.'}</p>
          {p.open && <a className="button main" href={p.open}>Open this part</a>}
          <div className="owner"><Avatar name={p.owner} /><div><strong>{p.owner}</strong><small>Develops this part</small></div></div>
        </aside>
      </div>
      <section className="band">
        <h2>The other parts</h2>
        <ul className="journey three">{others.map((x) => <li key={x.path}><Link to={x.path} className="glass"><strong>{x.name}</strong><span>{x.short}</span><small>{x.open ? 'Ready to use' : 'Being built'}</small></Link></li>)}</ul>
      </section>
    </>
  )
}

export function AboutPage() {
  return (
    <>
      <header className="page-head"><h1>About the project</h1>
        <p>We are four final year IT students at SLIIT. We are building one system for the whole life of an undergraduate research project.</p></header>
      <section className="band two top">
        <div><h2>The problem</h2>
          <p className="lead">Many students choose a supervisor without knowing who really works on their topic. Teams can be uneven, a few lecturers can get too many projects, and it is hard to see who did what.</p>
          <p className="lead">Most of this is planned by hand, so decisions take time and the reasons are often lost.</p></div>
        <div><h2>Our answer</h2>
          <p className="lead">The system supports the team, the supervisor and the coordinator at each step. It uses machine learning to recommend, and it explains each recommendation.</p>
          <p className="lead">People stay in charge. The coordinator confirms or changes every decision, and the reason is saved.</p></div>
      </section>
      <section className="glass proof">
        <h2>How we test the matching</h2>
        <p>We hid papers written by real researchers and asked the system to find the author. Its first answer was right 65% of the time. Guessing would be right about 2% of the time.</p>
        <p>This test used a public research dataset. Tests with SLIIT lecturers come next.</p>
      </section>
      <section className="band">
        <h2>The team</h2>
        <ul className="team">{PARTS.map((p) => (
          <li key={p.path} className="glass"><Avatar name={p.owner} /><div><strong>{p.owner}</strong><Link to={p.path}>{p.name}</Link></div></li>))}</ul>
        <p className="lead">The project belongs to the Software Systems and Technologies research group.</p>
      </section>
    </>
  )
}

const HELP: [string, [string, string][]][] = [
  ['For students', [
    ['How do I find a supervisor?', 'Create an account with your student ID and email. Then write your topic, keywords and abstract. The system shows the lecturers who fit it best.'],
    ['How long should my abstract be?', 'At least 50 words. Name the problem, your method, your data and who will use the result. Clear words give better matches.'],
    ['Will I get my first choice?', 'Not always. Your choices give extra points, but the coordinator also looks at the match and at how many teams each lecturer has.'],
    ['Can I change my request?', 'Yes, until the coordinator confirms your supervisors. Open “Change my request” after you sign in.'],
    ['Who sends the request in a team?', 'One person, usually the team leader. Each team can send one request.'],
  ]],
  ['For lecturers', [
    ['How do I open my page?', 'The coordinator gives you a personal code. Use it on the lecturer page to answer teams and update your profile.'],
    ['My research interests are wrong. What can I do?', 'Open “My profile” on the lecturer page and change them. The matching uses the new interests at once.'],
  ]],
  ['Accounts', [
    ['I forgot my password.', 'Ask the coordinator to reset it. You get a temporary password and choose a new one when you sign in.'],
    ['Why do I have to sign in again?', 'For your safety, a session ends after 8 hours.'],
  ]],
]

export function HelpPage() {
  return (
    <>
      <header className="page-head"><h1>Help</h1><p>Short answers to common questions. If yours is missing, <Link to="/contact">send us a message</Link>.</p></header>
      {HELP.map(([group, items]) => (
        <section key={group} className="band tight"><h2>{group}</h2>
          {items.map(([q, a]) => <details key={q} className="glass question"><summary>{q}</summary><p>{a}</p></details>)}</section>))}
    </>
  )
}

const EMPTY = { name: '', email: '', about: 'Question', text: '' }

export function ContactPage() {
  const [form, setForm] = useState(EMPTY)
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState(false)
  async function send(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setProblem('')
    try {
      await call('/site/contact', 'POST', form)
      setForm(EMPTY)
      setSent(true)
    } catch (e) {
      setProblem((e as Error).message)
    }
    setBusy(false)
  }
  return (
    <>
      <header className="page-head"><h1>Contact us</h1><p>Ask a question, report a problem or share an idea. The project team reads every message.</p></header>
      <div className="part">
        {sent
          ? <section className="glass" role="status"><h2>Your message is sent</h2><p>We will answer by email. Thank you for writing to us.</p>
              <div className="hero-actions"><button onClick={() => setSent(false)}>Write another message</button></div></section>
          : <form className="glass sv-form" onSubmit={send}>
              <div className="sv-change">
                <label>Name<input required minLength={2} maxLength={100} autoComplete="name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
                <label>Email<input type="email" required maxLength={200} autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
              </div>
              <label>What is it about?<select value={form.about} onChange={(e) => setForm({ ...form, about: e.target.value })}>
                {['Question', 'Problem', 'Suggestion', 'Other'].map((x) => <option key={x}>{x}</option>)}</select></label>
              <label>Message<textarea required minLength={10} maxLength={3000} rows={7} value={form.text} onChange={(e) => setForm({ ...form, text: e.target.value })} /></label>
              {problem && <Message kind="error">{problem}</Message>}
              <button className="primary" disabled={busy}>{busy ? 'Sending…' : 'Send message'}</button>
            </form>}
        <aside className="glass">
          <h2>Before you write</h2>
          <h3>Forgotten password</h3><p>Ask your FYP coordinator to reset it.</p>
          <h3>Your supervisor or panel</h3><p>Talk to your FYP coordinator, who makes these decisions.</p>
          <h3>How the system works</h3><p>See the <Link to="/help">help page</Link> first.</p>
          <h3>Where we are</h3><p>Faculty of Computing, SLIIT, Malabe, Sri Lanka</p>
        </aside>
      </div>
    </>
  )
}

export function PrivacyPage() {
  return (
    <>
      <header className="page-head"><h1>Privacy</h1><p>What the system saves, and who can see it.</p></header>
      <section className="glass prose">
        <h2>Students</h2>
        <p>We save your name, student ID, email, topic, abstract and choices. The coordinator can see them. Your supervisor and co-supervisor see your topic, abstract and team name. Other students cannot see your request.</p>
        <h2>Lecturers</h2>
        <p>Names, positions, research interests and publications come from the public SLIIT staff pages. Lecturers can change their interests. Topic ratings are optional, and exported ratings have no names.</p>
        <h2>Passwords and signing in</h2>
        <p>We save only a scrambled form of your password, which nobody can read. One cookie keeps you signed in for up to 8 hours. We do not use cookies for advertising or tracking.</p>
        <h2>Contact messages</h2>
        <p>We save your name, email and message so that the project team can answer. An admin can delete them.</p>
        <h2>Questions</h2>
        <p>To see, correct or delete your information, <Link to="/contact">write to us</Link>.</p>
      </section>
    </>
  )
}

export function MissingPage() {
  return <header className="page-head"><h1>This page does not exist</h1><p>The address may be old or mistyped.</p><p><Link to="/" className="button main">Go to the home page</Link></p></header>
}
