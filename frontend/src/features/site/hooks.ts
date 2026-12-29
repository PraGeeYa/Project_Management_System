import { useEffect, useState } from 'react'
import { useApi } from '../supervisor/api.ts'
import type { Me } from '../supervisor/api.ts'

/** The present address, such as "/about". Changes without loading the page again. */
export function usePath() {
  const [path, setPath] = useState(location.pathname)
  useEffect(() => {
    const change = () => setPath(location.pathname)
    addEventListener('popstate', change)
    return () => removeEventListener('popstate', change)
  }, [])
  return path.replace(/(.)\/$/, '$1')
}

/** Where the sign-in button goes: to the login page, or to the user's own page. */
export function useAccount() {
  const user = useApi<Me>('/auth/me').data?.user
  return user
    ? { signedIn: true, to: user.role === 'admin' ? '/supervisor.html' : '/student.html', name: 'My dashboard' }
    : { signedIn: false, to: '/login.html', name: 'Sign in' }
}
