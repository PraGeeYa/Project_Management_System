// The start page: http://localhost:5173/login.html
// To add it to the team's app instead:  <LoginPage />
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import LoginPage from './features/supervisor/LoginPage.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <LoginPage />
  </StrictMode>,
)
