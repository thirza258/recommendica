import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { initTheme } from './theme.ts'
import { initI18n } from './i18n.ts'

// index.html already applied the stored theme; this keeps it following the
// system setting and other tabs for the life of the page.
initTheme()
// Picks the interface language and starts fetching it before the first render.
initI18n()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
