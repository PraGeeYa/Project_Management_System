/**
 * The four parts of the system.
 *
 * Team members: when your part is ready, set `open` to its address, for example
 * open: '/teams.html'. The website then shows "Ready" and a button that opens it.
 */
export interface Part {
  path: string; name: string; short: string; owner: string; about: string; will: string[]; open?: string
}

export const PARTS: Part[] = [
  {
    path: '/team-formation', name: 'Teams and tasks', owner: 'E. T. Kavindhya',
    short: 'Form balanced teams from students’ skills, then plan and share the work.',
    about: 'Students describe their skills, experience and interests. The system groups them into balanced teams, explains why each team was formed, and helps the team plan its work.',
    will: ['Skill profiles for every student', 'Balanced teams with a compatibility score', 'Reasons for each team, and a choice of leader', 'Milestones, tasks and progress tracking'],
  },
  {
    path: '/supervisor-matching', name: 'Supervisors and panels', owner: 'W. M. P. K. Weerasekara', open: '/login.html',
    short: 'Match every topic with a supervisor, a co-supervisor and fair examiners.',
    about: 'The system compares a research topic with the published work of each lecturer. It then finds the best plan for all teams together, with fair workloads and a reason for every choice.',
    will: ['Supervisors and co-supervisors who fit the topic', 'A clear reason for every recommendation', 'Independent panels for all five evaluations', 'Repair of the whole plan when a lecturer leaves'],
  },
  {
    path: '/research-workspace', name: 'Research workspace', owner: 'H. S. H. Mendis',
    short: 'Meetings, documents, evaluations and research trends in one place.',
    about: 'A shared place for students and supervisors. It keeps meetings and documents together, manages evaluation days and marks, and shows which research topics are growing.',
    will: ['Meeting notes, actions and history', 'One library for papers and documents', 'Evaluation schedules, marks and feedback', 'Research trends and new topics'],
  },
  {
    path: '/contribution-wellbeing', name: 'Contribution and wellbeing', owner: 'N. A. Batagalla',
    short: 'Show what each member really did, and notice early when someone needs help.',
    about: 'The system collects evidence of each member’s work from code, tasks and documents. Weekly reflections help supervisors see early when a student may need support.',
    will: ['Contribution evidence from several sources', 'Weekly reflections with wellbeing trends', 'Evidence portfolios before each evaluation', 'Marks compared with the recorded evidence'],
  },
]
