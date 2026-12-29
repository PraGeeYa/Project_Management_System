// Opens the lecturer page on its own at http://localhost:5173/lecturer.html
// To add it to the team's app instead:  <LecturerPage />
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import LecturerPage from './features/supervisor/LecturerPage.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <LecturerPage />
  </StrictMode>,
)
