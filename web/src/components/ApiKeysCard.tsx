import { useEffect, useState } from 'react'
import { KeyRound, Plus, ShieldAlert, Trash2 } from 'lucide-react'
import { useI18n } from '../i18n'
import { useAuth } from '../context/auth'
import { useApi } from '../lib/useApi'
import { api } from '../lib/api'
import type { ApiKey, ApiKeyCreated } from '../lib/types'
import { errorMessage, fmt, formatDate, formatDateTime } from '../lib/utils'
import { Card, CardHeader } from './ui/Card'
import { Button } from './ui/Button'
import { CopyButton } from './ui/CopyButton'
import { Modal } from './ui/Modal'
import { ConfirmDialog } from './ui/ConfirmDialog'
import { Field, Input, Select } from './ui/Field'
import { EmptyState } from './ui/EmptyState'
import { Badge } from './ui/Badge'
import { Skeleton } from './ui/Spinner'
import { useToast } from './ui/Toast'

const EXPIRY_DAYS = [30, 90, 180, 365]

/** Lists, creates and revokes the API keys found under `path` (an agent's or a document project's). */
export function ApiKeysCard({
  path,
  description,
  emptyDescription,
}: {
  path: string
  description: string
  emptyDescription: string
}) {
  const { t, locale } = useI18n()
  const { can } = useAuth()
  const toast = useToast()
  const canManageKeys = can('api_keys:manage')
  const keys = useApi<ApiKey[]>(canManageKeys ? path : null)
  const [creating, setCreating] = useState(false)
  const [created, setCreated] = useState<ApiKeyCreated | null>(null)
  const [toDelete, setToDelete] = useState<ApiKey | null>(null)

  const removeKey = async () => {
    if (!toDelete) return
    try {
      await api.del(`${path}/${toDelete.id}`)
      keys.setData((list) => list?.filter((k) => k.id !== toDelete.id))
      toast.success(t.common.deleted)
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }

  return (
    <>
      <Card>
        <CardHeader
          icon={<KeyRound className="size-4" />}
          title={t.apiTab.keys}
          description={description}
          actions={
            canManageKeys ? (
              <Button size="sm" icon={<Plus className="size-4" />} onClick={() => setCreating(true)}>
                {t.apiTab.newKey}
              </Button>
            ) : undefined
          }
        />
        {!canManageKeys ? (
          <p className="p-5 text-[13px] text-muted">{t.apiTab.keysNoAccess}</p>
        ) : keys.error && !keys.data ? (
          <p className="p-5 text-sm text-red-600 dark:text-red-400">{keys.error}</p>
        ) : keys.loading && !keys.data ? (
          <div className="space-y-3 p-5">
            <Skeleton className="h-9 w-full" />
            <Skeleton className="h-9 w-full" />
          </div>
        ) : (keys.data ?? []).length === 0 ? (
          <EmptyState compact icon={<KeyRound />} title={t.apiTab.noKeys} description={emptyDescription} />
        ) : (
          <div className="overflow-x-auto">
            <table className="wb-table">
              <thead>
                <tr>
                  <th>{t.common.name}</th>
                  <th>{t.apiTab.prefix}</th>
                  <th>{t.common.created}</th>
                  <th>{t.apiTab.lastUsed}</th>
                  <th>{t.apiTab.expires}</th>
                  <th className="w-12" />
                </tr>
              </thead>
              <tbody>
                {(keys.data ?? []).map((k) => (
                  <tr key={k.id}>
                    <td className="font-medium text-fg">
                      <bdi>{k.name}</bdi>
                    </td>
                    <td>
                      <code className="wb-code rounded-[5px] border border-line bg-surface-2 px-1.5 py-0.5 font-mono text-[12px] text-fg-2">
                        {k.prefix}…
                      </code>
                    </td>
                    <td className="whitespace-nowrap text-muted">{formatDate(k.created_at, locale)}</td>
                    <td className="whitespace-nowrap text-muted">
                      {k.last_used_at ? formatDateTime(k.last_used_at, locale) : t.common.never}
                    </td>
                    <td className="whitespace-nowrap text-muted">
                      {!k.expires_at ? (
                        t.apiTab.expiryNever
                      ) : new Date(k.expires_at).getTime() <= Date.now() ? (
                        <Badge tone="danger">{t.apiTab.expired}</Badge>
                      ) : (
                        formatDate(k.expires_at, locale)
                      )}
                    </td>
                    <td className="text-end">
                      <Button
                        variant="danger-soft"
                        size="icon-sm"
                        onClick={() => setToDelete(k)}
                        aria-label={t.apiTab.deleteKey}
                        title={t.apiTab.deleteKey}
                      >
                        <Trash2 className="size-4" />
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <CreateKeyModal
        open={creating && canManageKeys}
        path={path}
        onClose={() => setCreating(false)}
        onCreated={(k) => {
          setCreating(false)
          setCreated(k)
          const { key: _secret, ...summary } = k
          keys.setData((list) => [...(list ?? []), summary])
        }}
      />

      <Modal
        open={created !== null}
        onClose={() => setCreated(null)}
        title={t.apiTab.createdTitle}
        footer={<Button onClick={() => setCreated(null)}>{t.apiTab.done}</Button>}
      >
        {created && (
          <>
            <div className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-3 text-[13px] text-amber-800 dark:border-amber-500/25 dark:bg-amber-500/10 dark:text-amber-200">
              <ShieldAlert className="mt-0.5 size-4 shrink-0" />
              {t.apiTab.createdWarning}
            </div>
            <div className="wb-code flex items-center gap-2 rounded-lg border border-line bg-surface-2 p-1.5 ps-3">
              <code className="min-w-0 flex-1 font-mono text-[13px] break-all text-fg select-all">{created.key}</code>
              <CopyButton value={created.key} variant="button" />
            </div>
          </>
        )}
      </Modal>

      <ConfirmDialog
        open={toDelete !== null}
        onClose={() => setToDelete(null)}
        onConfirm={removeKey}
        title={t.apiTab.deleteKey}
        description={toDelete ? fmt(t.apiTab.deleteKeyConfirm, { name: toDelete.name }) : undefined}
      />
    </>
  )
}

function CreateKeyModal({
  open,
  path,
  onClose,
  onCreated,
}: {
  open: boolean
  path: string
  onClose: () => void
  onCreated: (key: ApiKeyCreated) => void
}) {
  const { t } = useI18n()
  const toast = useToast()
  const [name, setName] = useState('')
  const [expiry, setExpiry] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (open) {
      setName('')
      setExpiry('')
      setBusy(false)
    }
  }, [open])

  const submit = async () => {
    if (!name.trim() || busy) return
    setBusy(true)
    try {
      const key = await api.post<ApiKeyCreated>(path, {
        name: name.trim(),
        ...(expiry ? { expires_in_days: Number(expiry) } : {}),
      })
      onCreated(key)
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
      size="sm"
      title={t.apiTab.newKey}
      onSubmit={submit}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            {t.common.cancel}
          </Button>
          <Button type="submit" loading={busy} disabled={!name.trim()}>
            {t.common.create}
          </Button>
        </>
      }
    >
      <Field label={t.apiTab.keyName}>
        {(id) => (
          <Input
            id={id}
            value={name}
            maxLength={80}
            onChange={(e) => setName(e.target.value)}
            placeholder={t.apiTab.keyNamePlaceholder}
          />
        )}
      </Field>
      <Field label={t.apiTab.expiry}>
        {(id) => (
          <Select id={id} value={expiry} onChange={(e) => setExpiry(e.target.value)}>
            <option value="">{t.apiTab.expiryNever}</option>
            {EXPIRY_DAYS.map((d) => (
              <option key={d} value={String(d)}>
                {fmt(t.apiTab.expiryDays, { n: d })}
              </option>
            ))}
          </Select>
        )}
      </Field>
    </Modal>
  )
}
