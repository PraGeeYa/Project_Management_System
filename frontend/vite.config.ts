import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // Each page file must be listed here, or "npm run build" leaves it out
  build: { rollupOptions: { input: ['index.html', 'login.html', 'student.html', 'supervisor.html', 'lecturer.html'] } },
})
