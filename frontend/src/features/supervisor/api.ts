import { useCallback, useEffect, useState } from 'react'

// Same host name as the page, so the browser sends the login cookie
const BASE = import.meta.env.VITE_ML_SERVICE_URL ?? `http://${location.hostname}:8000`

export async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE}/api${/^\/(student|lecturer|auth|site)\//.test(path) ? '' : '/supervisor'}${path}`, {
      method,
      credentials: 'include',
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new Error('Cannot reach the ML service. Start it, then reload this page.')
  }
  const data = await response.json().catch(() => null)
  // The session ended: go back to the login page
  if (response.status === 401 && !path.startsWith('/auth/')) location.replace('/login.html')
  if (!response.ok) {
    const detail = data?.detail
    throw new Error(
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((d) => `${d.loc?.at(-1)}: ${d.msg}`).join('. ')
          : 'Something went wrong.',
    )
  }
  return data as T
}

/** Loads data from the API. Call reload() after a change. */
export function useApi<T>(path: string) {
  const [state, setState] = useState<{ path: string; data?: T; error?: string }>({ path })
  const [version, setVersion] = useState(0)
  useEffect(() => {
    let active = true
    call<T>(path).then(
      (data) => active && setState({ path, data }),
      (e: Error) => active && setState({ path, error: e.message }),
    )
    return () => {
      active = false
    }
  }, [path, version])
  const reload = useCallback(() => setVersion((v) => v + 1), [])
  const fresh = state.path === path
  return { data: fresh ? state.data : undefined, error: fresh ? state.error : undefined, reload }
}

export type Answer = 'waiting' | 'accepted' | 'declined'
export type Level = 'strong' | 'good' | 'possible' | 'weak'
export interface User { username: string; name: string; role: 'admin' | 'student'; email: string; must_change: boolean }
export interface Me { user: User | null; needs_admin: boolean }
export interface Account extends User { team: string }
export interface Person { id: string; name: string; role: string; department: string }
export interface Explained extends Person {
  score: number
  level: Level
  average_score: number
  contributions: { feature: string; points: number }[]
  reasons: string[]
  covered_topics: string[]
  papers: { title: string; year: number | null; similarity: number }[]
  warning: string | null
}
export interface Row {
  project_id: string
  project_title: string
  topics: string[]
  supervisor?: Explained
  co_supervisor?: Explained & { fills_gap: string[]; gap_reason: string }
  better_matches?: (Person & { score: number })[]
  problem?: string
  team: string
  choices: { id: string; name: string }[]
  choice_number?: number | null
}
export interface Summary {
  teams_with_choices: number
  got_first_choice: number
  got_any_choice: number
  projects_allocated: number
  projects_left_out: number
  total_value: number
  average_supervisor_score: number
  lowest_supervisor_score: number
  workload_spread: number
}
export interface Allocation {
  fairness: number
  rows: Row[]
  compare: { one_by_one?: Summary; without_choices?: Summary; all_together?: Summary }
  decisions: Record<string, {
    project_title: string; supervisor: string; co_supervisor: string; changed: boolean; reason: string
    answers: { answer: Answer; reason: string }[]
  }>
}
export interface Lecturer extends Person {
  interests: string
  paper_count: number
  available: boolean
  can_supervise: boolean
  max_supervise: number
  current_supervise: number
  max_co_supervise: number
  current_co_supervise: number
  max_panels: number
  busy_slots: string[]
  settings_confirmed: boolean
  confirmed_here: number
  confirmed_co_here: number
  code: string | null
  rated: number
  recent_papers: { title: string; year: number | null }[]
  profile: Record<string, string>
}
export interface Project {
  id: string; title: string; abstract: string; keywords: string; departments: string[]; confirmed: boolean
  slots: Record<string, string>
  team: string; owner: string; status: string; comment: string; choices: string[]
  similar: { id: string; title: string; similarity: number }[]
}
export interface Match extends Person {
  score: number; level: Level; covered_topics: string[]; blocked_because: string[]
}
export interface PanelRow {
  project_id: string
  project_title: string
  slot: string | null
  members: (Person & { score: number; level: Level; reason: string })[]
  problem: string | null
  excluded: { name: string; because: string[] }[]
}
export interface Panels {
  size: number
  ready: number
  rows: PanelRow[]
  decisions: Record<string, { members: string[]; changed: boolean; reason: string }>
}
type Metrics = Record<string, number>
export interface Overview {
  source: 'sample' | 'real'
  database: string
  lecturers: number
  papers: number
  projects: number
  confirmed: number
  waiting: number
  messages: number
  broken: number
  panels: Record<string, number>
  departments: string[]
  settings_missing: number
  stages: string[]
  weights: Metrics
  model: {
    researchers: number
    hidden_papers: number
    find_the_author: Record<string, Metrics>
    expert_ratings_error: Record<string, Metrics>
    repair_test?: {
      trials: number; projects: number; leaving: number; researchers: number
      results: Record<string, Metrics>
    }
    allocation_test?: {
      trials: number; projects: number; researchers: number; places_each: number
      results: Record<string, Metrics>
    }
  }
}
export interface RepairSummary {
  teams_left_out: number; other_teams_moved: number; examiners_lost: number
  broken_teams_score: number; total_value: number
}
export interface RepairPlan {
  rows: {
    project_id: string; project_title: string; team: string; forced: boolean; why: string[]
    old: Person[]; problem?: string; examiners_lost?: string[]
    new: (Person & { score: number; level: Level; reasons?: string[]; adds?: string[]; warning?: string | null })[] | null
  }[]
  panel_rows: { stage: string; project_title: string; removed: string[]; added: string[]; missing: number }[]
  compare: { patch_only: RepairSummary; ours: RepairSummary; from_zero: RepairSummary }
}
export interface HistoryItem {
  id: number; time: string; action: string; project_id: string
  recommended: string; final: string; reason: string; decided_by: string
}

export interface Suggestion extends Person {
  level: Level
  reasons: string[]
  covered_topics: string[]
  has_place: boolean
  papers: { title: string; year: number | null }[]
  co_supervisors: (Person & { adds: string[] })[]
}
export interface StudentMatches {
  check: { ready: boolean; advice: string[]; topics: string[] }
  similar_exists: boolean
  supervisors: Suggestion[]
}
export interface RequestStatus {
  status: 'submitted' | 'review' | 'returned' | 'confirmed'
  team: string; title: string; keywords: string; abstract: string; comment: string
  preferences: string[]; choices: string[]
  supervisor: string | null; co_supervisor: string | null; accepted: boolean
}
export interface ContactMessage { id: string; name: string; email: string; about: string; text: string; time: string; done: boolean }
export interface LecturerTeam {
  project_id: string; title: string; team: string; abstract: string
  role: string; partner: string; answer: Answer; reason: string
}
export interface LecturerHome {
  name: string; role: string; interests: string; papers: number
  available: boolean; can_supervise: boolean; agreed: boolean
  max_supervise: number; used: number; max_co_supervise: number; co_used: number
  teams: LecturerTeam[]
  topics: { id: string; title: string; abstract: string; rating: number | null }[]
}
export interface RatingSummary {
  lecturers: number; ratings: number; pairs: number
  methods: { name: string; error: number; low: number | null; high: number | null }[]
  by_rating: { rating: number; count: number; average_score: number | null }[]
  rows: { lecturer: string; topic: string; rating: number; system_score: number; closest_paper: number }[]
}

const FEATURE_NAMES: Record<string, string> = {
  closest_paper: 'Closest paper',
  several_papers: 'Several related papers',
  topic_match: 'Research area',
  recent_work: 'Recent work',
}

export function featureName(key: string) {
  return FEATURE_NAMES[key] ?? key
}

const HOME = { admin: '/supervisor.html', student: '/student.html' }
export const goHome = (user: User) => location.replace(HOME[user.role])
