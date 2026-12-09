import { useEffect, useRef, useState } from 'react'
import brandMarkUrl from '../assets/gogdansk-logo.webp'

export function BrandMarkLink() {
  return (
    <a className="brand" href="#/">
      <img
        className="brand__mark"
        src={brandMarkUrl}
        width={48}
        height={48}
        alt=""
        aria-hidden="true"
        decoding="async"
        fetchPriority="high"
      />
      <span className="brand__lockup">
        <span className="brand__text">
          <span className="brand__go">Go</span>
          <span className="brand__city">Gdańsk</span>
        </span>
        <span className="brand__tagline" aria-hidden="true">
          ZTM · Trasy na żywo
        </span>
      </span>
    </a>
  )
}

/** Pełne wideo z prezentacją aplikacji (wdrożona wersja online); działa też z lokalnie uruchomionej kopii. */
export const DEMO_VIDEO_URL = 'https://jpajak479.pl/gogdansk/film/gogdansk.mp4'

/** Okrągły przycisk obok mikrofonu (poza zielonym pasem nawigacji); otwiera okno z odtwarzaczem filmu. */
export function DemoVideoButton() {
  const [open, setOpen] = useState(false)
  const dialogRef = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (open && !dialog.open) {
      // showModal daje focus trap, Escape i zamykanie tła; bez niego (stare przeglądarki, jsdom) pokazujemy okno atrybutem.
      if (typeof dialog.showModal === 'function') dialog.showModal()
      else dialog.setAttribute('open', '')
    } else if (!open && dialog.open) {
      if (typeof dialog.close === 'function') dialog.close()
      else dialog.removeAttribute('open')
    }
  }, [open])

  return (
    <>
      <button
        type="button"
        className="voice-trigger video-link"
        aria-label="Film z prezentacją aplikacji"
        aria-haspopup="dialog"
        title="Film z prezentacją"
        onClick={() => setOpen(true)}
      >
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">
          <path d="M8 5.5v13l11-6.5z" fill="currentColor" />
        </svg>
      </button>
      <dialog
        ref={dialogRef}
        className="video-dialog"
        aria-label="Film z prezentacją GoGdańsk"
        onClose={() => setOpen(false)}
        onClick={(event) => {
          if (event.target === event.currentTarget) setOpen(false)
        }}
      >
        <div className="video-dialog__bar">
          <span className="video-dialog__title">Film z prezentacją</span>
          <button
            type="button"
            className="video-dialog__close"
            aria-label="Zamknij film"
            onClick={() => setOpen(false)}
          >
            ×
          </button>
        </div>
        {open && (
          <video
            className="video-dialog__player"
            src={DEMO_VIDEO_URL}
            controls
            autoPlay
            playsInline
            preload="metadata"
          >
            Twoja przeglądarka nie odtwarza wideo. <a href={DEMO_VIDEO_URL}>Pobierz film</a>.
          </video>
        )}
      </dialog>
    </>
  )
}

export function MainNav({ currentPath }: { currentPath: string }) {
  const onMap = currentPath === '/'
  const onRoutes = currentPath === '/trasy' || currentPath.startsWith('/trasy/')
  return (
    <nav aria-label="Główna nawigacja">
      <a href="#/" aria-current={onMap ? 'page' : undefined}>
        Mapa
      </a>
      <a href="#/trasy" aria-current={onRoutes ? 'page' : undefined}>
        Moje trasy
      </a>
    </nav>
  )
}
