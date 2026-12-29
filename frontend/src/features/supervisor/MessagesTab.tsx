import { useState } from 'react'
import { call, useApi } from './api.ts'
import type { ContactMessage } from './api.ts'
import { Choices, Loading, Message, PersonName } from './parts.tsx'
import { toast } from './toast.ts'

export default function MessagesTab({ onChange }: { onChange: () => void }) {
  const { data, error, reload } = useApi<ContactMessage[]>('/site/messages')
  const [show, setShow] = useState<'new' | 'done'>('new')
  const [asking, setAsking] = useState('')
  const [problem, setProblem] = useState('')
  if (error) return <Message kind="error">{error}</Message>
  if (!data) return <Loading />
  async function act(path: string, method: string, text: string) {
    setAsking('')
    setProblem('')
    try {
      await call(`/site/messages/${path}`, method)
      toast(text)
      reload()
      onChange()
    } catch (e) {
      setProblem((e as Error).message)
    }
  }
  const count = (done: boolean) => data.filter((m) => m.done === done).length
  const shown = data.filter((m) => m.done === (show === 'done'))
  return (
    <>
      <Choices label="Show" value={show} onChange={setShow} options={[['new', `New (${count(false)})`], ['done', `Answered (${count(true)})`]]} />
      {problem && <Message kind="error">{problem}</Message>}
      {!shown.length && <section className="sv-card sv-empty"><h2>No messages here</h2><p>Messages from the Contact page appear here.</p></section>}
      {shown.map((m) => (
        <article key={m.id} className="sv-card">
          <div className="sv-suggest"><PersonName name={m.name}>{m.email}</PersonName><small>{m.about}, {new Date(m.time).toLocaleString()}</small></div>
          <p style={{ whiteSpace: 'pre-wrap' }}>{m.text}</p>
          <div className="sv-actions">
            {asking === m.id
              ? <><button onClick={() => setAsking('')}>Cancel</button><button className="primary" onClick={() => act(m.id, 'DELETE', 'Message deleted')}>Yes, delete it</button></>
              : <><button onClick={() => setAsking(m.id)}>Delete</button>
                  <button onClick={() => act(`${m.id}/done`, 'PUT', m.done ? 'Moved to new' : 'Marked as answered')}>{m.done ? 'Move to new' : 'Mark as answered'}</button>
                  <a className="sv-reply" href={`mailto:${encodeURIComponent(m.email)}?subject=${encodeURIComponent('Your message to Research Projects')}`}>Reply by email</a></>}
          </div>
        </article>))}
    </>
  )
}
