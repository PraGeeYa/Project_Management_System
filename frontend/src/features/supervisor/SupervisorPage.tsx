import { useEffect, useState } from 'react'
import { useApi } from './api.ts'
import type { Overview, User } from './api.ts'
import AccountsTab from './AccountsTab.tsx'
import AllocationTab from './AllocationTab.tsx'
import HistoryTab from './HistoryTab.tsx'
import LecturersTab from './LecturersTab.tsx'
import MessagesTab from './MessagesTab.tsx'
import OverviewTab from './OverviewTab.tsx'
import PanelsTab from './PanelsTab.tsx'
import ProjectsTab from './ProjectsTab.tsx'
import RepairTab from './RepairTab.tsx'
import RequestsTab from './RequestsTab.tsx'
import ResultsTab from './ResultsTab.tsx'
import { Message } from './parts.tsx'
import { Guard, PasswordForm, UserMenu } from './session.tsx'
import { Frame } from '../site/Frame.tsx'

// key, name, what the page is for, icon path
const PAGES = [
  ['overview', 'Overview', 'What to do next, and how far the semester is.', 'M3 9 10 3l7 6v8H3z M8 17v-5h4v5'],
  ['requests', 'Requests', 'Topics that student teams have sent to you.', 'M3 4h14v10H9l-4 3v-3H3z'],
  ['allocation', 'Allocation', 'Choose supervisors and co-supervisors for all open projects together.', 'M4 5c6 0 6 10 12 10 M4 15c2.500 0 4-1.500 5-3 M12 7c1-1.200 2-2 4-2'],
  ['panels', 'Panels', 'Choose independent examiners for each evaluation.', 'M7 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M2 17c0-3 2-5 5-5s5 2 5 5 M13 3.500a3 3 0 0 1 0 5.500 M15 12.500c2 .7 3 2.300 3 4.500'],
  ['repair', 'Repair', 'Fix confirmed teams and panels when a lecturer leaves or declines.', 'M16 7a6 6 0 1 0 .5 5 M16.500 3v4.500H12'],
  ['projects', 'Projects', 'Add projects, set their rules, and see every lecturer ranked.', 'M5 2h7l4 4v12H5z M8 9h5 M8 13h5'],
  ['lecturers', 'Lecturers', 'Workload, availability and codes for the lecturer page.', 'M10 9a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7z M3 18c0-4 3-6 7-6s7 2 7 6'],
  ['results', 'Test results', 'How well the system works, for the report and viva.', 'M3 17h14 M5 14V9 M10 14V4 M15 14v-3'],
  ['history', 'History', 'Every decision, who made it and why.', 'M10 18a8 8 0 1 0 0-16 8 8 0 0 0 0 16z M10 6v4.500l3 2'],
  ['messages', 'Messages', 'Questions sent from the Contact page.', 'M3 5h14v10H3z M3 6l7 5 7-5'],
  ['accounts', 'Accounts', 'Student and admin accounts.', 'M5 9h10v8H5z M7 9V6a3 3 0 0 1 6 0v3'],
] as const
type Page = (typeof PAGES)[number][0] | 'password'
const fromAddress = (): Page => PAGES.find(([key]) => key === location.hash.slice(1))?.[0] ?? 'overview'

export default function SupervisorPage() {
  return <Guard role="admin">{(user) => <Admin user={user} />}</Guard>
}

function Admin({ user }: { user: User }) {
  const [page, setPage] = useState<Page>(fromAddress)
  const { data, error, reload } = useApi<Overview>('/overview')
  // The address keeps the page, so Reload and Back work
  useEffect(() => {
    const change = () => setPage(fromAddress())
    addEventListener('hashchange', change)
    return () => removeEventListener('hashchange', change)
  }, [])
  function open(next: string) {
    history.pushState(null, '', `#${next}`)
    setPage(next as Page)
    scrollTo(0, 0)
  }
  const [, title, about] = PAGES.find(([key]) => key === page) ?? ['', 'Your account', 'Change the password you use to sign in.']
  const count = (key: string) => (key === 'requests' ? data?.waiting : key === 'repair' ? data?.broken : key === 'messages' ? data?.messages : 0)
  return (
    <Frame kind="wide">
      <div className="sv-shell">
      <aside className="sv-side">
        <nav aria-label="Pages">
          {PAGES.map(([key, name, , icon]) => (
            <button key={key} aria-current={key === page ? 'page' : undefined} onClick={() => open(key)}>
              <svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={icon} /></svg>
              {name}{count(key) ? <span className="count">{count(key)}</span> : null}
            </button>))}
        </nav>
        <UserMenu user={user} onPassword={() => setPage('password')} />
      </aside>
      <div className="sv-page">
        <header><h1>{title}</h1><p>{about}</p></header>
        <main>
          {error && <Message kind="error">{error}</Message>}
          {data?.source === 'sample' && <Message kind="warning">Sample data: these lecturers and projects are invented.</Message>}
          {page === 'password' && <PasswordForm onDone={() => open('overview')} />}
          {data && page === 'overview' && <OverviewTab overview={data} onOpen={open} />}
          {data && page === 'requests' && <RequestsTab onChange={reload} />}
          {data && page === 'allocation' && <AllocationTab onChange={reload} />}
          {data && page === 'panels' && <PanelsTab stages={data.stages} />}
          {data && page === 'repair' && <RepairTab stages={data.stages} broken={data.broken} onChange={reload} />}
          {data && page === 'projects' && <ProjectsTab onChange={reload} departments={data.departments} stages={data.stages} />}
          {data && page === 'lecturers' && <LecturersTab onChange={reload} />}
          {data && page === 'results' && <ResultsTab overview={data} />}
          {data && page === 'history' && <HistoryTab />}
          {page === 'messages' && <MessagesTab onChange={reload} />}
          {page === 'accounts' && <AccountsTab me={user} />}
        </main>
      </div>
      </div>
    </Frame>
  )
}
