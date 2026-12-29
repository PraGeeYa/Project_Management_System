import { useEffect } from 'react'
import type { ReactNode } from 'react'
import { PARTS } from './components.ts'
import { Frame } from './Frame.tsx'
import HomePage from './HomePage.tsx'
import { AboutPage, ContactPage, HelpPage, MissingPage, PartPage, PrivacyPage } from './InfoPages.tsx'
import { usePath } from './hooks.ts'

const PAGES: Record<string, [string, ReactNode]> = {
  '/': ['Home', <HomePage />], '/about': ['About', <AboutPage />], '/help': ['Help', <HelpPage />],
  '/contact': ['Contact', <ContactPage />], '/privacy': ['Privacy', <PrivacyPage />],
  ...Object.fromEntries(PARTS.map((p) => [p.path, [p.name, <PartPage key={p.path} part={p} />]])),
}

/** The public website. The signed-in pages have their own files: login.html, student.html and so on. */
export default function Website() {
  const path = usePath()
  const [title, page] = PAGES[path] ?? ['Page not found', <MissingPage />]
  useEffect(() => {
    document.title = `${title} - Research Projects`
  }, [title])
  return <Frame path={path} kind="site"><main>{page}</main></Frame>
}
