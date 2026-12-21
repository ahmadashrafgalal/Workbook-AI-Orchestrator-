import { useEffect, useState } from 'react'
import { Code2, KeyRound, Link2, Plus, ShieldAlert, Trash2 } from 'lucide-react'
import { useI18n } from '../../i18n'
import { useAuth } from '../../context/auth'
import { useApi } from '../../lib/useApi'
import { api } from '../../lib/api'
import type { Agent, ApiKey, ApiKeyCreated } from '../../lib/types'
import { errorMessage, fmt, formatDate, formatDateTime } from '../../lib/utils'
import { Card, CardHeader } from '../../components/ui/Card'
import { Button } from '../../components/ui/Button'
import { CopyButton } from '../../components/ui/CopyButton'
import { Modal } from '../../components/ui/Modal'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { Field, Input, Select } from '../../components/ui/Field'
import { Segmented } from '../../components/ui/Tabs'
import { EmptyState } from '../../components/ui/EmptyState'
import { Badge } from '../../components/ui/Badge'
import { Skeleton } from '../../components/ui/Spinner'
import { useToast } from '../../components/ui/Toast'

const EXPIRY_DAYS = [30, 90, 180, 365]

type SampleKey = 'curl' | 'python' | 'javascript' | 'simple'

function buildSamples(base: string, agentId: string): Record<SampleKey, string> {
  return {
    curl: `curl ${base}/chat/completions \\
  -H "Authorization: Bearer $WORKBOOK_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "model": "${agentId}",
    "messages": [{"role": "user", "content": "Hello!"}]
  }'`,
    python: `# pip install openai
import os
from openai import OpenAI

client = OpenAI(
    base_url="${base}",
    api_key=os.environ["WORKBOOK_API_KEY"],
)

response = client.chat.completions.create(
    model="${agentId}",  # optional — the key already identifies the agent
    messages=[{"role": "user", "content": "Hello!"}],
)
print(response.choices[0].message.content)

# Streaming
stream = client.chat.completions.create(
    model="${agentId}",
    messages=[{"role": "user", "content": "Summarise our leave policy."}],
    stream=True,
)
for chunk in stream:
    print(chunk.choices[0].delta.content or "", end="", flush=True)`,
    javascript: `const response = await fetch("${base}/chat/completions", {
  method: "POST",
  headers: {
    "Authorization": \`Bearer \${process.env.WORKBOOK_API_KEY}\`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    model: "${agentId}",
    messages: [{ role: "user", content: "Hello!" }],
  }),
});

const data = await response.json();
console.log(data.choices[0].message.content);`,
    simple: `# Simple chat — returns the answer with citations.
curl ${base}/chat \\
  -H "Authorization: Bearer $WORKBOOK_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"message": "Hello!"}'

# Response:
# {
#   "answer": "...",
#   "conversation_id": "...",
#   "message_id": "...",
#   "citations": [ { "filename": "...", "content": "...", "score": 0.82 } ]
# }

# Continue the same conversation:
curl ${base}/chat \\
  -H "Authorization: Bearer $WORKBOOK_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"message": "And for part-time staff?", "conversation_id": "<conversation_id>"}'`,
  }
}

export function ApiTab({ agent }: { agent: Agent }) {
  const { t, locale } = useI18n()
  const toast = useToast()
  const { can } = useAuth()
  const canManageKeys = can('api_keys:manage')
  // Listing keys needs `api_keys:manage` too; viewers only get the endpoint and samples.
  const keys = useApi<ApiKey[]>(canManageKeys ? `/api/agents/${agent.id}/keys` : null)
  const [creating, setCreating] = useState(false)
  const [created, setCreated] = useState<ApiKeyCreated | null>(null)
  const [toDelete, setToDelete] = useState<ApiKey | null>(null)
  const [sample, setSample] = useState<SampleKey>('curl')

  const base = `${window.location.origin}/v1`
  const samples = buildSamples(base, agent.id)

  const removeKey = async () => {
    if (!toDelete) return
    try {
      await api.del(`/api/agents/${agent.id}/keys/${toDelete.id}`)
      keys.setData((list) => list?.filter((k) => k.id !== toDelete.id))
      toast.success(t.common.deleted)
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader icon={<Link2 className="size-4" />} title={t.apiTab.endpoint} description={t.apiTab.endpointDesc} />
        <div className="grid gap-4 p-5 md:grid-cols-2">
          <ReadonlyValue label={t.apiTab.baseUrl} value={base} />
          <ReadonlyValue label={t.apiTab.agentId} value={agent.id} />
        </div>
      </Card>

      <Card>
        <CardHeader
          icon={<KeyRound className="size-4" />}
          title={t.apiTab.keys}
          description={t.apiTab.keysDesc}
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
          <EmptyState compact icon={<KeyRound />} title={t.apiTab.noKeys} description={t.apiTab.noKeysDesc} />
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

      <Card>
        <CardHeader icon={<Code2 className="size-4" />} title={t.apiTab.samples} description={t.apiTab.samplesDesc} />
        <div className="p-5">
          <Segmented<SampleKey>
            value={sample}
            onChange={setSample}
            items={[
              { key: 'curl', label: t.apiTab.curl },
              { key: 'python', label: t.apiTab.python },
              { key: 'javascript', label: t.apiTab.javascript },
              { key: 'simple', label: t.apiTab.simple },
            ]}
          />
          <div className="wb-code relative mt-4 overflow-hidden rounded-[10px] border border-line bg-(--wb-code-bg)">
            <div className="flex items-center justify-between border-b border-white/10 px-4 py-2">
              <span className="font-mono text-[12px] text-zinc-400">
                {sample === 'python' ? 'python' : sample === 'javascript' ? 'javascript' : 'bash'}
              </span>
              <CopyButton value={samples[sample]} variant="dark" />
            </div>
            <pre className="overflow-x-auto p-4 font-mono text-[12.5px] leading-6 text-zinc-200">
              <code>{samples[sample]}</code>
            </pre>
          </div>
        </div>
      </Card>

      <CreateKeyModal
        open={creating && canManageKeys}
        agentId={agent.id}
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
    </div>
  )
}

function ReadonlyValue({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="mb-1.5 text-[13px] font-medium text-fg">{label}</div>
      <div className="wb-code flex items-center gap-1 rounded-lg border border-line bg-surface-2 py-1 ps-3 pe-1">
        <code className="min-w-0 flex-1 truncate font-mono text-[13px] text-fg-2">{value}</code>
        <CopyButton value={value} />
      </div>
    </div>
  )
}

function CreateKeyModal({
  open,
  agentId,
  onClose,
  onCreated,
}: {
  open: boolean
  agentId: string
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
      const key = await api.post<ApiKeyCreated>(`/api/agents/${agentId}/keys`, {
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
