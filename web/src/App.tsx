import { lazy } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { ServerCrash } from 'lucide-react'
import { useAuth } from './context/auth'
import { useI18n } from './i18n'
import { AppLayout } from './components/layout/AppLayout'
import { Button } from './components/ui/Button'
import { Spinner } from './components/ui/Spinner'
import { LogoMark } from './components/ui/Logo'
import { LoginPage, SetupPage } from './pages/AuthPages'
import { OverviewPage } from './pages/OverviewPage'
import { AgentsPage } from './pages/AgentsPage'
import { KnowledgeListPage } from './pages/KnowledgeListPage'
import { NotFoundPage } from './pages/NotFoundPage'

// Heavier pages are split into their own chunks.
const AgentPage = lazy(() => import('./pages/agent/AgentPage').then((m) => ({ default: m.AgentPage })))
const KnowledgeDetailPage = lazy(() =>
  import('./pages/KnowledgeDetailPage').then((m) => ({ default: m.KnowledgeDetailPage })),
)
const DocumentsPage = lazy(() => import('./pages/documents/DocumentsPage').then((m) => ({ default: m.DocumentsPage })))
const DocumentProjectPage = lazy(() =>
  import('./pages/documents/ProjectPage').then((m) => ({ default: m.ProjectPage })),
)
const ModelsPage = lazy(() => import('./pages/ModelsPage').then((m) => ({ default: m.ModelsPage })))
const AuditPage = lazy(() => import('./pages/AuditPage').then((m) => ({ default: m.AuditPage })))
const SettingsPage = lazy(() => import('./pages/SettingsPage').then((m) => ({ default: m.SettingsPage })))

function BootScreen() {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-5 bg-bg">
      <LogoMark className="size-12 animate-pulse" />
      <Spinner className="size-5 text-brand-500" />
    </div>
  )
}

function BootError({ message, onRetry }: { message: string | null; onRetry: () => void }) {
  const { t } = useI18n()
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-4 bg-bg p-6 text-center">
      <div className="flex size-12 items-center justify-center rounded-2xl bg-red-50 text-red-600 dark:bg-red-500/15 dark:text-red-400">
        <ServerCrash className="size-6" />
      </div>
      <div>
        <h1 className="text-lg font-semibold text-fg">{t.auth.serverUnreachable}</h1>
        {message && <p className="mt-1 text-sm text-muted">{message}</p>}
      </div>
      <Button onClick={onRetry}>{t.common.retry}</Button>
    </div>
  )
}

function AppRoutes() {
  const { status, bootError, setupDone, user, retryBoot } = useAuth()
  const location = useLocation()

  if (status === 'loading') return <BootScreen />
  if (status === 'error') return <BootError message={bootError} onRetry={retryBoot} />

  if (!setupDone) {
    return (
      <Routes>
        <Route path="/setup" element={<SetupPage />} />
        <Route path="*" element={<Navigate to="/setup" replace />} />
      </Routes>
    )
  }

  if (!user) {
    const from = location.pathname !== '/login' && location.pathname !== '/setup' ? location.pathname : undefined
    return (
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="*" element={<Navigate to="/login" replace state={from ? { from } : undefined} />} />
      </Routes>
    )
  }

  const redirectTo = (location.state as { from?: string } | null)?.from ?? '/'

  return (
    <Routes>
      <Route path="/login" element={<Navigate to={redirectTo} replace />} />
      <Route path="/setup" element={<Navigate to="/" replace />} />
      <Route element={<AppLayout />}>
        <Route index element={<OverviewPage />} />
        <Route path="agents" element={<AgentsPage />} />
        <Route path="agents/:id" element={<AgentPage />} />
        <Route path="knowledge" element={<KnowledgeListPage />} />
        <Route path="knowledge/:id" element={<KnowledgeDetailPage />} />
        <Route path="documents" element={<DocumentsPage />} />
        <Route path="documents/:id" element={<DocumentProjectPage />} />
        <Route path="models" element={<ModelsPage />} />
        <Route path="audit" element={<AuditPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  )
}
