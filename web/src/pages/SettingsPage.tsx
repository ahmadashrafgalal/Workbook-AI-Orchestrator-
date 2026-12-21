import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react'
import { CircleAlert, Monitor, Moon, Pencil, Plus, Search, Sun, Trash2 } from 'lucide-react'
import { useI18n, type Lang } from '../i18n'
import { useAuth } from '../context/auth'
import { useTheme, type ThemePref } from '../context/theme'
import { useApi } from '../lib/useApi'
import { api } from '../lib/api'
import { ROLES, type Role, type User } from '../lib/types'
import { cn, errorMessage, fmt, formatDate, formatDateTime, MIN_PASSWORD_LENGTH } from '../lib/utils'
import { PageHeader, Avatar } from '../components/ui/PageHeader'
import { Card, CardBody, CardFooter } from '../components/ui/Card'
import { Button } from '../components/ui/Button'
import { Badge } from '../components/ui/Badge'
import { Skeleton } from '../components/ui/Spinner'
import { Segmented } from '../components/ui/Tabs'
import { Modal } from '../components/ui/Modal'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { Checkbox, Field, Input, Select } from '../components/ui/Field'
import { LogoMark } from '../components/ui/Logo'
import { useToast } from '../components/ui/Toast'

const VERSION = '0.1.0'

/* ------------------------------------------------------------------------- */
/* Layout helpers                                                            */
/* ------------------------------------------------------------------------- */

/** Two-column settings block: title + description on the start side, content on the end side. */
function Section({ title, description, children }: { title: ReactNode; description?: ReactNode; children: ReactNode }) {
  return (
    <section className="grid gap-x-10 gap-y-4 py-8 first:pt-2 lg:grid-cols-[minmax(0,15rem)_minmax(0,1fr)]">
      <div className="lg:pt-1">
        <h2 className="text-[14px] font-semibold text-fg">{title}</h2>
        {description && <p className="mt-1 text-[13px] leading-relaxed text-muted">{description}</p>}
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  )
}

/** A single label/value line inside a settings card. */
function Row({ label, hint, children, className }: { label: ReactNode; hint?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <div className={cn('flex flex-wrap items-center justify-between gap-x-6 gap-y-2 px-5 py-3.5', className)}>
      <div className="min-w-0">
        <div className="text-[13.5px] font-medium text-fg">{label}</div>
        {hint && <div className="mt-0.5 text-[12.5px] text-muted">{hint}</div>}
      </div>
      <div className="flex shrink-0 items-center">{children}</div>
    </div>
  )
}

function InlineError({ message }: { message: string }) {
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

/* ------------------------------------------------------------------------- */
/* Page                                                                      */
/* ------------------------------------------------------------------------- */

export function SettingsPage() {
  const { t, locale, lang, setLang } = useI18n()
  const { user, can } = useAuth()
  const { pref, setPref } = useTheme()

  if (!user) return null

  return (
    <div>
      <PageHeader title={t.settings.title} description={t.settings.subtitle} className="mb-2" />

      <div className="max-w-[1040px] divide-y divide-line">
        <Section title={t.settings.profile} description={t.settings.profileDesc}>
          <Card className="divide-y divide-line">
            <div className="flex items-center gap-3.5 px-5 py-4">
              <Avatar name={user.name} className="size-10 text-[13px]" />
              <div className="min-w-0">
                <p className="truncate text-[14px] font-semibold text-fg" dir="auto">
                  {user.name}
                </p>
                <p className="truncate text-[13px] text-muted" dir="auto">
                  {user.email}
                </p>
              </div>
            </div>
            <Row label={t.settings.role} hint={t.roleHints[user.role]}>
              <RoleBadge role={user.role} />
            </Row>
            <Row label={t.settings.memberSince}>
              <span className="text-[13px] text-fg-2 tabular-nums">{formatDate(user.created_at, locale)}</span>
            </Row>
          </Card>
        </Section>

        <Section title={t.settings.preferences} description={t.settings.preferencesDesc}>
          <Card className="divide-y divide-line">
            <Row label={t.userMenu.language} hint={t.settings.languageHint}>
              <Segmented<Lang>
                value={lang}
                onChange={setLang}
                items={[
                  { key: 'en', label: t.userMenu.english },
                  { key: 'ar', label: t.userMenu.arabic },
                ]}
              />
            </Row>
            <Row label={t.userMenu.theme} hint={t.settings.themeHint}>
              <Segmented<ThemePref>
                value={pref}
                onChange={setPref}
                items={[
                  { key: 'light', label: t.userMenu.themeLight, icon: <Sun /> },
                  { key: 'dark', label: t.userMenu.themeDark, icon: <Moon /> },
                  { key: 'system', label: t.userMenu.themeSystem, icon: <Monitor /> },
                ]}
              />
            </Row>
          </Card>
        </Section>

        <Section title={t.settings.security} description={t.settings.securityDesc}>
          <PasswordCard />
        </Section>

        {can('users:manage') && (
          <Section title={t.settings.users} description={t.settings.usersDesc}>
            <UsersCard currentUserId={user.id} />
          </Section>
        )}

        <Section title={t.settings.about}>
          <Card className="divide-y divide-line">
            <div className="flex items-start gap-3.5 px-5 py-4">
              <LogoMark className="size-8" />
              <div className="min-w-0">
                <p className="text-[14px] font-semibold text-fg">{t.app.name}</p>
                <p className="mt-0.5 text-[13px] leading-relaxed text-muted">{t.settings.aboutDesc}</p>
              </div>
            </div>
            <Row label={t.settings.versionLabel}>
              <code className="font-mono text-[12.5px] text-fg-2" dir="ltr" title={fmt(t.settings.version, { v: VERSION })}>
                {VERSION}
              </code>
            </Row>
          </Card>
        </Section>
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------------- */
/* Users                                                                     */
/* ------------------------------------------------------------------------- */

function UsersCard({ currentUserId }: { currentUserId: string }) {
  const { t, locale } = useI18n()
  const toast = useToast()
  const users = useApi<User[]>('/api/users')
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState<User | null>(null)
  const [toDelete, setToDelete] = useState<User | null>(null)
  const [query, setQuery] = useState('')

  const remove = async () => {
    if (!toDelete) return
    try {
      await api.del(`/api/users/${toDelete.id}`)
      users.setData((list) => list?.filter((u) => u.id !== toDelete.id))
      toast.success(t.common.deleted)
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }

  const all = users.data
  const visible = useMemo(() => {
    const list = all ?? []
    const q = query.trim().toLowerCase()
    if (!q) return list
    return list.filter((u) => u.name.toLowerCase().includes(q) || u.email.toLowerCase().includes(q))
  }, [all, query])

  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-3 py-2.5">
        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute start-2.5 top-1/2 size-3.5 -translate-y-1/2 text-subtle" />
          <Input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t.settings.searchUsers}
            aria-label={t.settings.searchUsers}
            className="ps-8"
          />
        </div>
        {all && <span className="text-[12.5px] text-muted tabular-nums">{fmt(t.settings.usersCount, { n: all.length })}</span>}
        <Button variant="secondary" className="ms-auto" icon={<Plus />} onClick={() => setAdding(true)}>
          {t.settings.addUser}
        </Button>
      </div>

      {users.loading && !users.data ? (
        <div className="divide-y divide-line">
          {[0, 1, 2].map((i) => (
            <div key={i} className="flex h-12 items-center gap-3 px-3.5">
              <Skeleton className="size-7 rounded-full" />
              <Skeleton className="h-3 w-40" />
              <Skeleton className="ms-auto h-3 w-16" />
            </div>
          ))}
        </div>
      ) : users.error ? (
        <div className="p-4">
          <InlineError message={users.error} />
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="wb-table">
            <thead>
              <tr>
                <th>{t.common.name}</th>
                <th>{t.settings.role}</th>
                <th>{t.settings.status}</th>
                <th className="max-md:hidden">{t.settings.lastLogin}</th>
                <th className="max-xl:hidden">{t.common.created}</th>
                <th className="w-px">
                  <span className="sr-only">{t.common.actions}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {visible.length === 0 ? (
                <tr>
                  <td colSpan={6} className="text-center text-[13px] text-muted">
                    {t.settings.noUsersMatch}
                  </td>
                </tr>
              ) : (
                visible.map((u) => (
                  <tr key={u.id}>
                    <td className="w-full max-w-0">
                      <div className="flex items-center gap-3">
                        <Avatar name={u.name} />
                        <div className="min-w-0 leading-tight">
                          <div className="flex min-w-0 items-center gap-2">
                            <span className="truncate font-medium text-fg" dir="auto">
                              {u.name}
                            </span>
                            {u.id === currentUserId && (
                              <span className="shrink-0 rounded-[5px] bg-surface-2 px-1.5 py-px text-[11px] font-medium text-muted ring-1 ring-line ring-inset">
                                {t.settings.you}
                              </span>
                            )}
                          </div>
                          <div className="mt-0.5 truncate text-[12.5px] text-muted" dir="auto">
                            {u.email}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td>
                      <RoleBadge role={u.role} />
                    </td>
                    <td className="whitespace-nowrap">
                      <Badge tone={u.is_active ? 'success' : 'neutral'} dot>
                        {u.is_active ? t.settings.active : t.settings.inactive}
                      </Badge>
                    </td>
                    <td className="whitespace-nowrap text-[13px] text-muted tabular-nums max-md:hidden">
                      {u.last_login_at ? formatDateTime(u.last_login_at, locale) : t.common.never}
                    </td>
                    <td className="whitespace-nowrap text-[13px] text-muted tabular-nums max-xl:hidden">
                      {formatDate(u.created_at, locale)}
                    </td>
                    <td className="whitespace-nowrap">
                      <div className="flex items-center justify-end gap-0.5">
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          onClick={() => setEditing(u)}
                          aria-label={t.settings.editUser}
                          title={t.settings.editUser}
                        >
                          <Pencil className="size-3.5!" />
                        </Button>
                        {u.id !== currentUserId ? (
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            className="hover:text-red-600 dark:hover:text-red-400"
                            onClick={() => setToDelete(u)}
                            aria-label={t.common.delete}
                            title={t.common.delete}
                          >
                            <Trash2 className="size-3.5!" />
                          </Button>
                        ) : (
                          <span className="inline-block w-7" aria-hidden="true" />
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      <AddUserModal
        open={adding}
        onClose={() => setAdding(false)}
        onAdded={(u) => users.setData((list) => [...(list ?? []), u])}
      />
      <EditUserModal
        user={editing}
        onClose={() => setEditing(null)}
        onSaved={(u) => users.setData((list) => list?.map((x) => (x.id === u.id ? u : x)))}
      />
      <ConfirmDialog
        open={toDelete !== null}
        onClose={() => setToDelete(null)}
        onConfirm={remove}
        title={t.settings.deleteUserTitle}
        description={toDelete ? fmt(t.settings.deleteUserDesc, { name: toDelete.name }) : undefined}
      />
    </Card>
  )
}

function AddUserModal({ open, onClose, onAdded }: { open: boolean; onClose: () => void; onAdded: (u: User) => void }) {
  const { t } = useI18n()
  const toast = useToast()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<Role>('viewer')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (open) {
      setName('')
      setEmail('')
      setPassword('')
      setRole('viewer')
      setBusy(false)
    }
  }, [open])

  const tooShort = password.length > 0 && password.length < MIN_PASSWORD_LENGTH
  const canSubmit = name.trim() && email.trim() && password.length >= MIN_PASSWORD_LENGTH

  const submit = async () => {
    if (!canSubmit || busy) return
    setBusy(true)
    try {
      const u = await api.post<User>('/api/users', { name: name.trim(), email: email.trim(), password, role })
      onAdded(u)
      toast.success(t.settings.userAdded)
      onClose()
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      locked={busy}
      title={t.settings.addUserTitle}
      description={t.settings.usersDesc}
      onSubmit={submit}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            {t.common.cancel}
          </Button>
          <Button type="submit" loading={busy} disabled={!canSubmit}>
            {t.settings.addUser}
          </Button>
        </>
      }
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t.auth.fullName}>
          {(id) => <Input id={id} value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" />}
        </Field>
        <Field label={t.auth.email}>
          {(id) => (
            <Input
              id={id}
              type="email"
              dir="auto"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="off"
            />
          )}
        </Field>
      </div>
      <Field label={t.auth.password} hint={t.auth.passwordHint} error={tooShort ? t.auth.passwordTooShort : null}>
        {(id) => (
          <Input
            id={id}
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
            aria-invalid={tooShort || undefined}
          />
        )}
      </Field>
      <Field label={t.settings.role} hint={t.roleHints[role]}>
        {(id) => <RoleSelect id={id} value={role} onChange={setRole} />}
      </Field>
    </Modal>
  )
}

function RoleBadge({ role }: { role: Role }) {
  const { t } = useI18n()
  return <Badge tone={role === 'admin' ? 'brand' : 'neutral'}>{t.roles[role] ?? role}</Badge>
}

function RoleSelect({ id, value, onChange }: { id: string; value: Role; onChange: (role: Role) => void }) {
  const { t } = useI18n()
  return (
    <Select id={id} value={value} onChange={(e) => onChange(e.target.value as Role)}>
      {ROLES.map((r) => (
        <option key={r} value={r}>
          {t.roles[r]}
        </option>
      ))}
    </Select>
  )
}

function EditUserModal({
  user,
  onClose,
  onSaved,
}: {
  user: User | null
  onClose: () => void
  onSaved: (u: User) => void
}) {
  const { t } = useI18n()
  const toast = useToast()
  const [name, setName] = useState('')
  const [role, setRole] = useState<Role>('viewer')
  const [active, setActive] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (user) {
      setName(user.name)
      setRole(user.role)
      setActive(user.is_active)
      setBusy(false)
      setError(null)
    }
  }, [user])

  const changes: { name?: string; role?: Role; is_active?: boolean } = {}
  if (user) {
    if (name.trim() && name.trim() !== user.name) changes.name = name.trim()
    if (role !== user.role) changes.role = role
    if (active !== user.is_active) changes.is_active = active
  }
  const dirty = Object.keys(changes).length > 0

  const submit = async () => {
    if (!user || !dirty || busy) return
    setBusy(true)
    setError(null)
    try {
      const updated = await api.patch<User>(`/api/users/${user.id}`, changes)
      onSaved(updated)
      toast.success(t.settings.userUpdated)
      onClose()
    } catch (err) {
      // e.g. "The last active admin cannot be demoted or deactivated"
      setError(errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <Modal
      open={user !== null}
      onClose={onClose}
      locked={busy}
      title={user ? fmt(t.settings.editUserTitle, { name: user.name }) : t.settings.editUser}
      description={user ? <span dir="auto">{user.email}</span> : undefined}
      onSubmit={submit}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            {t.common.cancel}
          </Button>
          <Button type="submit" loading={busy} disabled={!dirty || !name.trim()}>
            {t.common.saveChanges}
          </Button>
        </>
      }
    >
      {error && <InlineError message={error} />}
      <Field label={t.auth.fullName}>
        {(id) => <Input id={id} value={name} maxLength={200} onChange={(e) => setName(e.target.value)} autoComplete="off" />}
      </Field>
      <Field label={t.settings.role} hint={t.roleHints[role]}>
        {(id) => <RoleSelect id={id} value={role} onChange={setRole} />}
      </Field>
      <label className="flex cursor-pointer items-start gap-3 rounded-[8px] border border-line px-3 py-2.5 transition-colors hover:bg-surface-2/60">
        <Checkbox checked={active} onChange={setActive} className="mt-0.5" />
        <span>
          <span className="block text-[13.5px] font-medium text-fg">{t.settings.accountActive}</span>
          <span className="mt-0.5 block text-[12.5px] text-muted">{t.settings.accountActiveHint}</span>
        </span>
      </label>
    </Modal>
  )
}

/* ------------------------------------------------------------------------- */
/* Password                                                                  */
/* ------------------------------------------------------------------------- */

function PasswordCard() {
  const { t } = useI18n()
  const { changePassword } = useAuth()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const tooShort = next.length > 0 && next.length < MIN_PASSWORD_LENGTH
  const mismatch = confirm.length > 0 && confirm !== next
  const canSubmit = current.length > 0 && next.length >= MIN_PASSWORD_LENGTH && confirm === next

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!canSubmit || busy) return
    setBusy(true)
    setError(null)
    try {
      // On success every session is revoked and the app returns to the login page.
      await changePassword(current, next)
    } catch (err) {
      setError(errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit}>
      <Card>
        <CardBody className="space-y-4 pt-5">
          {error && <InlineError message={error} />}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t.settings.currentPassword}>
              {(id) => (
                <Input
                  id={id}
                  type="password"
                  autoComplete="current-password"
                  value={current}
                  onChange={(e) => setCurrent(e.target.value)}
                />
              )}
            </Field>
            <div className="max-sm:hidden" aria-hidden="true" />
            <Field label={t.settings.newPassword} hint={t.auth.passwordHint} error={tooShort ? t.auth.passwordTooShort : null}>
              {(id) => (
                <Input
                  id={id}
                  type="password"
                  autoComplete="new-password"
                  value={next}
                  onChange={(e) => setNext(e.target.value)}
                  aria-invalid={tooShort || undefined}
                />
              )}
            </Field>
            <Field label={t.settings.confirmNewPassword} error={mismatch ? t.auth.passwordMismatch : null}>
              {(id) => (
                <Input
                  id={id}
                  type="password"
                  autoComplete="new-password"
                  value={confirm}
                  onChange={(e) => setConfirm(e.target.value)}
                  aria-invalid={mismatch || undefined}
                />
              )}
            </Field>
          </div>
        </CardBody>
        <CardFooter className="justify-between">
          <p className="text-[12.5px] text-muted">{t.settings.changePasswordNote}</p>
          <Button type="submit" loading={busy} disabled={!canSubmit}>
            {t.settings.changePassword}
          </Button>
        </CardFooter>
      </Card>
    </form>
  )
}
