import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  // The backend allows http://localhost:5173 only, so never move to another port.
  server: { port: 5173, strictPort: true },
})
