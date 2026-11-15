import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// Vitest bez trybu `globals` nie rejestruje automatycznego sprzątania po każdym teście.
afterEach(() => cleanup())
