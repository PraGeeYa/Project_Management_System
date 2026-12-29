// Opens this component on its own at http://localhost:5173/supervisor.html
// To add it to the team's app instead:  <SupervisorPage />
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import SupervisorPage from './features/supervisor/SupervisorPage.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <SupervisorPage />
  </StrictMode>,
)
