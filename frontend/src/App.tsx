import { BrandMarkLink, DemoVideoButton, MainNav } from './components/BrandBar'
import { DesignSwitcher } from './components/DesignSwitcher'
import { ErrorBoundary } from './components/ErrorBoundary'
import { MapPage } from './pages/MapPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { useEffect } from 'react'
import { DesignVariantProvider } from './lib/designVariants'
import { matchRoute, pageTitle, useHashRoute } from './lib/router'

const isId = (value: string) => /^\d+$/.test(value)

function isWorkspaceRoute(path: string): boolean {
  if (path === '/' || path === '/trasy' || path === '/trasy/nowa') return true
  const detail = matchRoute(path, '/trasy/:id')
  if (detail && isId(detail.id)) return true
  const edit = matchRoute(path, '/trasy/:id/edytuj')
  if (edit && isId(edit.id)) return true
  return false
}

export default function App() {
  const { path, navigate } = useHashRoute()
  useEffect(() => {
    document.title = pageTitle(path)
  }, [path])

  const inMapWorkspace = isWorkspaceRoute(path)
  const brandNav = (
    <>
      <BrandMarkLink />
      <MainNav currentPath={path} />
      <DemoVideoButton />
    </>
  )

  return (
    <DesignVariantProvider>
      <div className={inMapWorkspace ? 'app app--map' : 'app'}>
        {inMapWorkspace ? (
          <DesignSwitcher floating />
        ) : (
          <header className="site-header">
            {brandNav}
            <DesignSwitcher />
          </header>
        )}
        <main>
          {inMapWorkspace ? (
            <ErrorBoundary key="workspace">
              <MapPage navigate={navigate} currentPath={path} embeddedHeader={brandNav} />
            </ErrorBoundary>
          ) : (
            <ErrorBoundary key={path}>
              <NotFoundPage />
            </ErrorBoundary>
          )}
        </main>
        {!inMapWorkspace && (
          <footer className="site-footer">
            Dane: ZTM Gdańsk (otwarte dane). Czasy dojścia pieszo są szacunkiem, nie nawigacją.
          </footer>
        )}
      </div>
    </DesignVariantProvider>
  )
}
