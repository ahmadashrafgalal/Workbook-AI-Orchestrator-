import { useState, type FormEvent, type ReactNode } from 'react'
import { CircleAlert, Info, Languages, Moon, Sun } from 'lucide-react'
import { useI18n } from '../i18n'
import { useAuth } from '../context/auth'
import { useTheme } from '../context/theme'
import { Button } from '../components/ui/Button'
import { Field, Input } from '../components/ui/Field'
import { Logo } from '../components/ui/Logo'
import { errorMessage, MIN_PASSWORD_LENGTH } from '../lib/utils'

/** Inputs on the auth screens are a touch taller than in-app controls. */
const AUTH_INPUT = 'h-9'

function AuthShell({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  const { t, toggleLang } = useI18n()
  const { resolved, toggle } = useTheme()

  return (
    <div className="relative isolate flex min-h-dvh flex-col bg-bg">
      {/* Dotted canvas, fading out from the top. */}
      <div
        aria-hidden="true"
        className="wb-dots pointer-events-none absolute inset-x-0 top-0 -z-10 h-[520px] opacity-70 [mask-image:radial-gradient(ellipse_70%_100%_at_50%_0%,black_0%,transparent_75%)]"
      />

      <header className="flex items-center justify-end gap-0.5 p-3">
        <Button
          variant="ghost"
          size="sm"
          onClick={toggleLang}
          icon={<Languages />}
          title={t.userMenu.language}
        >
          {t.userMenu.switchLanguage}
        </Button>
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={toggle}
          aria-label={t.userMenu.theme}
          title={t.userMenu.theme}
        >
          {resolved === 'dark' ? <Sun /> : <Moon />}
        </Button>
      </header>

      <main className="flex flex-1 items-start justify-center px-5 pt-[8vh] pb-16 sm:pt-[12vh]">
        <div className="w-full max-w-[360px] animate-slide-up">
          <Logo className="h-7" />
          <h1 className="mt-8 text-[20px] leading-7 font-semibold text-fg">{title}</h1>
          <p className="mt-1 text-[13.5px] leading-relaxed text-muted">{subtitle}</p>
          <div className="mt-6">{children}</div>
        </div>
      </main>

      <footer className="px-5 pb-6 text-center text-[12px] text-subtle">{t.app.name}</footer>
    </div>
  )
}

function FormNotice({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <div
      role="status"
      className="flex items-start gap-2.5 rounded-[8px] border border-line bg-surface px-3 py-2.5 text-[13px] leading-snug text-fg-2"
    >
      <Info className="mt-px size-4 shrink-0 text-muted" />
      <span>{message}</span>
    </div>
  )
}

function FormError({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <div
      role="alert"
      className="flex items-start gap-2.5 rounded-[8px] border border-red-200 bg-red-50/70 px-3 py-2.5 text-[13px] leading-snug text-red-700 dark:border-red-500/25 dark:bg-red-500/[0.07] dark:text-red-300"
    >
      <CircleAlert className="mt-px size-4 shrink-0" />
      <span dir="auto">{message}</span>
    </div>
  )
}

export function LoginPage() {
  const { t } = useI18n()
  const { login, notice } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await login(email.trim(), password)
    } catch (err) {
      setError(errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <AuthShell title={t.auth.loginTitle} subtitle={t.auth.loginSubtitle}>
      <form onSubmit={submit} className="space-y-4">
        {!error && <FormNotice message={notice ? t.auth.notices[notice] : null} />}
        <FormError message={error} />
        <Field label={t.auth.email}>
          {(id) => (
            <Input
              id={id}
              type="email"
              autoComplete="username"
              required
              autoFocus
              dir="auto"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={AUTH_INPUT}
            />
          )}
        </Field>
        <Field label={t.auth.password}>
          {(id) => (
            <Input
              id={id}
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={AUTH_INPUT}
            />
          )}
        </Field>
        <Button type="submit" size="lg" className="mt-2 w-full" loading={busy}>
          {busy ? t.auth.signingIn : t.auth.signIn}
        </Button>
      </form>
    </AuthShell>
  )
}

export function SetupPage() {
  const { t } = useI18n()
  const { setup } = useAuth()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (password.length < MIN_PASSWORD_LENGTH) return setError(t.auth.passwordTooShort)
    if (password !== confirm) return setError(t.auth.passwordMismatch)
    setBusy(true)
    setError(null)
    try {
      await setup(name.trim(), email.trim(), password)
    } catch (err) {
      setError(errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <AuthShell title={t.auth.setupTitle} subtitle={t.auth.setupSubtitle}>
      <form onSubmit={submit} className="space-y-4">
        <FormError message={error} />
        <Field label={t.auth.fullName}>
          {(id) => (
            <Input
              id={id}
              required
              autoFocus
              autoComplete="name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className={AUTH_INPUT}
            />
          )}
        </Field>
        <Field label={t.auth.email}>
          {(id) => (
            <Input
              id={id}
              type="email"
              required
              autoComplete="email"
              dir="auto"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={AUTH_INPUT}
            />
          )}
        </Field>
        <Field label={t.auth.password} hint={t.auth.passwordHint}>
          {(id) => (
            <Input
              id={id}
              type="password"
              required
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={AUTH_INPUT}
            />
          )}
        </Field>
        <Field label={t.auth.confirmPassword}>
          {(id) => (
            <Input
              id={id}
              type="password"
              required
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              className={AUTH_INPUT}
            />
          )}
        </Field>
        <Button type="submit" size="lg" className="mt-2 w-full" loading={busy}>
          {t.auth.createAdmin}
        </Button>
      </form>
    </AuthShell>
  )
}
