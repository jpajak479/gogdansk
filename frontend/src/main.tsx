import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './styles/grafit.css'
import './styles/krem.css'
import './styles/szalwia.css'
import './styles/variants.css'
import { initDesignVariant } from './lib/designVariants'
import App from './App.tsx'

initDesignVariant()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
