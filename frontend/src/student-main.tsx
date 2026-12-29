// Opens the student page on its own at http://localhost:5173/student.html
// To add it to the team's app instead:  <StudentPage />
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import StudentPage from './features/supervisor/StudentPage.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <StudentPage />
  </StrictMode>,
)
