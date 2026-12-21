import { useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { BookText, BrainCircuit, Info, Library, MessageCircle, Save, SlidersHorizontal } from 'lucide-react'
import { useI18n } from '../../i18n'
import { useApi } from '../../lib/useApi'
import { api } from '../../lib/api'
import type { Agent, AgentWritable, KnowledgeBase, Model, RetrievalMode } from '../../lib/types'
import { cn, errorMessage, fmt } from '../../lib/utils'
import { Card, CardHeader } from '../../components/ui/Card'
import { Button } from '../../components/ui/Button'
import { Checkbox, Field, Input, Select, Textarea } from '../../components/ui/Field'
import { Skeleton } from '../../components/ui/Spinner'
import { useToast } from '../../components/ui/Toast'

type Form = {
  name: string
  description: string
  instructions: string
  model_id: string
  temperature: number
  /** '' = no limit (model default). */
  max_tokens: string
  top_k: number
  welcome_message: string
  knowledge_base_ids: string[]
  retrieval_mode: RetrievalMode
  /** '' = automatic. */
  score_threshold: string
  rerank_model_id: string
  query_rewrite: boolean
}

function toForm(a: Agent): Form {
  return {
    name: a.name,
    description: a.description ?? '',
    instructions: a.instructions ?? '',
    model_id: a.model_id ?? '',
    temperature: a.temperature ?? 0.3,
    max_tokens: a.max_tokens != null ? String(a.max_tokens) : '',
    top_k: a.top_k ?? 4,
    welcome_message: a.welcome_message ?? '',
    knowledge_base_ids: [...(a.knowledge_base_ids ?? [])],
    retrieval_mode: a.retrieval_mode ?? 'hybrid',
    score_threshold: a.score_threshold != null ? String(a.score_threshold) : '',
    rerank_model_id: a.rerank_model_id ?? '',
    query_rewrite: a.query_rewrite ?? true,
  }
}

function sameForm(a: Form, b: Form) {
  return (
    a.name === b.name &&
    a.description === b.description &&
    a.instructions === b.instructions &&
    a.model_id === b.model_id &&
    a.temperature === b.temperature &&
    a.max_tokens === b.max_tokens &&
    a.top_k === b.top_k &&
    a.welcome_message === b.welcome_message &&
    a.retrieval_mode === b.retrieval_mode &&
    a.score_threshold === b.score_threshold &&
    a.rerank_model_id === b.rerank_model_id &&
    a.query_rewrite === b.query_rewrite &&
    [...a.knowledge_base_ids].sort().join() === [...b.knowledge_base_ids].sort().join()
  )
}

function parseThreshold(value: string): number | null {
  const n = Number(value)
  return value.trim() === '' || !Number.isFinite(n) ? null : Math.max(-1, Math.min(1, n))
}

function parseMaxTokens(value: string): number | null {
  const n = Math.round(Number(value))
  return value.trim() === '' || !Number.isFinite(n) || n < 1 ? null : Math.min(32000, n)
}

export function SetupTab({
  agent,
  onSaved,
  readOnly = false,
}: {
  agent: Agent
  onSaved: (a: Agent) => void
  /** The user lacks `agents:manage`: show the setup without edit controls. */
  readOnly?: boolean
}) {
  const { t } = useI18n()
  const toast = useToast()
  const models = useApi<Model[]>('/api/models?type=chat')
  const kbs = useApi<KnowledgeBase[]>('/api/knowledge')
  const rerankers = useApi<Model[]>('/api/models?type=rerank')
  const initial = useMemo(() => toForm(agent), [agent])
  const [form, setForm] = useState<Form>(initial)
  const [saving, setSaving] = useState(false)

  const dirty = !sameForm(form, initial)
  const set = <K extends keyof Form>(key: K, value: Form[K]) => setForm((f) => ({ ...f, [key]: value }))

  const save = async () => {
    if (readOnly || !form.name.trim()) return
    setSaving(true)
    try {
      const body: AgentWritable = {
        name: form.name.trim(),
        description: form.description,
        instructions: form.instructions,
        model_id: form.model_id || null,
        temperature: form.temperature,
        max_tokens: parseMaxTokens(form.max_tokens),
        top_k: form.top_k,
        welcome_message: form.welcome_message,
        knowledge_base_ids: form.knowledge_base_ids,
        retrieval_mode: form.retrieval_mode,
        score_threshold: parseThreshold(form.score_threshold),
        rerank_model_id: form.rerank_model_id || null,
        query_rewrite: form.query_rewrite,
      }
      const updated = await api.patch<Agent>(`/api/agents/${agent.id}`, body)
      onSaved(updated)
      setForm(toForm(updated))
      toast.success(t.common.saved)
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  const toggleKb = (id: string, on: boolean) =>
    set('knowledge_base_ids', on ? [...form.knowledge_base_ids, id] : form.knowledge_base_ids.filter((k) => k !== id))

  const chatModels = models.data ?? []
  const modelMissing = form.model_id && !models.loading && !chatModels.some((m) => m.id === form.model_id)
  const tempFill = `${(form.temperature / 2) * 100}%`

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        void save()
      }}
      className={readOnly ? undefined : 'pb-24'}
    >
      {readOnly && (
        <div className="mb-5">
          <Hint>{t.agentSetup.readOnly}</Hint>
        </div>
      )}
      <fieldset disabled={readOnly} className="contents">
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <div className="space-y-6">
          <Card>
            <CardHeader icon={<BookText className="size-4" />} title={t.agentSetup.instructions} description={t.agentSetup.instructionsDesc} />
            <div className="p-5">
              <Textarea
                aria-label={t.agentSetup.instructions}
                value={form.instructions}
                onChange={(e) => set('instructions', e.target.value)}
                placeholder={t.agentSetup.instructionsPlaceholder}
                className="min-h-[340px] font-mono text-[13px] leading-6"
                spellCheck={false}
              />
              <p className="mt-2 text-end text-[12px] text-subtle tabular-nums">{form.instructions.length}</p>
            </div>
          </Card>

          <Card>
            <CardHeader icon={<MessageCircle className="size-4" />} title={t.agentSetup.welcome} description={t.agentSetup.welcomeDesc} />
            <div className="p-5">
              <Textarea
                aria-label={t.agentSetup.welcome}
                rows={3}
                value={form.welcome_message}
                onChange={(e) => set('welcome_message', e.target.value)}
                placeholder={t.agentSetup.welcomePlaceholder}
              />
            </div>
          </Card>
        </div>

        <div className="space-y-6">
          <Card>
            <CardHeader title={t.agentSetup.general} description={t.agentSetup.generalDesc} />
            <div className="space-y-4 p-5">
              <Field label={t.common.name}>
                {(id) => <Input id={id} value={form.name} onChange={(e) => set('name', e.target.value)} required maxLength={120} />}
              </Field>
              <Field label={t.common.description} optional={t.common.optional}>
                {(id) => (
                  <Textarea id={id} rows={2} value={form.description} onChange={(e) => set('description', e.target.value)} />
                )}
              </Field>
            </div>
          </Card>

          <Card>
            <CardHeader icon={<BrainCircuit className="size-4" />} title={t.agentSetup.model} description={t.agentSetup.modelDesc} />
            <div className="space-y-5 p-5">
              <Field label={t.agentSetup.chatModel}>
                {(id) =>
                  models.loading && !models.data ? (
                    <Skeleton className="h-9 w-full" />
                  ) : (
                    <Select id={id} value={form.model_id} onChange={(e) => set('model_id', e.target.value)}>
                      <option value="">{t.agentSetup.selectModel}</option>
                      {modelMissing && <option value={form.model_id}>{agent.model_label ?? form.model_id}</option>}
                      {chatModels.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.label || m.name} — {m.provider_name}
                        </option>
                      ))}
                    </Select>
                  )
                }
              </Field>
              {!models.loading && chatModels.length === 0 && (
                <Hint>
                  {t.agentSetup.noChatModels}{' '}
                  <Link to="/models" className="font-medium text-brand-600 underline-offset-2 hover:underline dark:text-brand-300">
                    {t.agentSetup.addModelLink}
                  </Link>
                </Hint>
              )}

              <Field
                label={t.agentSetup.temperature}
                hint={t.agentSetup.temperatureHint}
                aside={
                  <span className="rounded-md bg-surface-2 px-2 py-0.5 font-mono text-[12px] text-fg tabular-nums">
                    {form.temperature.toFixed(2)}
                  </span>
                }
              >
                {(id) => (
                  <input
                    id={id}
                    type="range"
                    min={0}
                    max={2}
                    step={0.05}
                    value={form.temperature}
                    onChange={(e) => set('temperature', Number(e.target.value))}
                    className="wb-range block w-full"
                    style={{ ['--wb-fill' as string]: tempFill }}
                  />
                )}
              </Field>

              <Field label={t.agentSetup.topK} hint={t.agentSetup.topKHint}>
                {(id) => (
                  <Input
                    id={id}
                    type="number"
                    min={0}
                    max={20}
                    value={form.top_k}
                    onChange={(e) => set('top_k', Math.max(0, Math.min(20, Math.round(Number(e.target.value) || 0))))}
                    className="w-28"
                  />
                )}
              </Field>

              <Field label={t.agentSetup.maxTokens} hint={t.agentSetup.maxTokensHint} optional={t.common.optional}>
                {(id) => (
                  <Input
                    id={id}
                    type="number"
                    min={1}
                    max={32000}
                    step={1}
                    inputMode="numeric"
                    value={form.max_tokens}
                    onChange={(e) => set('max_tokens', e.target.value)}
                    className="w-36"
                  />
                )}
              </Field>
            </div>
          </Card>

          <Card>
            <CardHeader icon={<Library className="size-4" />} title={t.agentSetup.knowledge} description={t.agentSetup.knowledgeDesc} />
            <div className="p-3">
              {kbs.loading && !kbs.data ? (
                <div className="space-y-2 p-2">
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-10 w-full" />
                </div>
              ) : (kbs.data ?? []).length === 0 ? (
                <div className="p-2">
                  <Hint>
                    {t.agentSetup.noKnowledge}{' '}
                    <Link to="/knowledge" className="font-medium text-brand-600 hover:underline dark:text-brand-300">
                      {t.agentSetup.createKnowledgeLink}
                    </Link>
                  </Hint>
                </div>
              ) : (
                <ul className="space-y-1">
                  {(kbs.data ?? []).map((kb) => {
                    const checked = form.knowledge_base_ids.includes(kb.id)
                    return (
                      <li key={kb.id}>
                        <label
                          className={cn(
                            'flex cursor-pointer items-center gap-3 rounded-[8px] border px-3 py-2 transition-colors',
                            checked ? 'border-brand-500/35 bg-accent-soft' : 'border-line hover:bg-surface-2',
                          )}
                        >
                          <Checkbox checked={checked} onChange={(on) => toggleKb(kb.id, on)} />
                          <span className="min-w-0 flex-1">
                            <span className="block truncate text-[13.5px] font-medium text-fg">
                              <bdi>{kb.name}</bdi>
                            </span>
                            <span className="block text-[12px] text-muted">
                              {fmt(t.agentSetup.docs, { n: kb.document_count })} · {fmt(t.agentSetup.chunks, { n: kb.chunk_count })}
                            </span>
                          </span>
                        </label>
                      </li>
                    )
                  })}
                </ul>
              )}
            </div>
          </Card>

          <Card>
            <CardHeader
              icon={<SlidersHorizontal className="size-4" />}
              title={t.agentSetup.retrieval}
              description={t.agentSetup.retrievalDesc}
            />
            <div className="space-y-5 p-5">
              <Field label={t.agentSetup.retrievalMode} hint={t.agentSetup.retrievalModeHint[form.retrieval_mode]}>
                {(id) => (
                  <Select
                    id={id}
                    value={form.retrieval_mode}
                    onChange={(e) => set('retrieval_mode', e.target.value as RetrievalMode)}
                  >
                    {(['hybrid', 'semantic', 'keyword'] as const).map((m) => (
                      <option key={m} value={m}>
                        {t.agentSetup.modes[m]}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
              <Field label={t.agentSetup.reranker} hint={t.agentSetup.rerankerHint} optional={t.common.optional}>
                {(id) => (
                  <Select id={id} value={form.rerank_model_id} onChange={(e) => set('rerank_model_id', e.target.value)}>
                    <option value="">{t.agentSetup.noReranker}</option>
                    {(rerankers.data ?? []).map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.label} · {m.provider_name}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
              <Field label={t.agentSetup.threshold} hint={t.agentSetup.thresholdHint} optional={t.common.optional}>
                {(id) => (
                  <Input
                    id={id}
                    type="number"
                    min={-1}
                    max={1}
                    step={0.01}
                    inputMode="decimal"
                    placeholder={t.agentSetup.thresholdAuto}
                    value={form.score_threshold}
                    onChange={(e) => set('score_threshold', e.target.value)}
                    className="w-36"
                  />
                )}
              </Field>
              <label className="flex cursor-pointer items-start gap-3">
                <Checkbox
                  checked={form.query_rewrite}
                  onChange={(on) => set('query_rewrite', on)}
                  className="mt-0.5"
                />
                <span>
                  <span className="block text-[13.5px] font-medium text-fg">{t.agentSetup.queryRewrite}</span>
                  <span className="block text-[12.5px] text-muted">{t.agentSetup.queryRewriteHint}</span>
                </span>
              </label>
            </div>
          </Card>
        </div>
      </div>

      </fieldset>

      {/* Sticky save bar */}
      {!readOnly && (
      <div
        className={cn(
          'pointer-events-none fixed inset-x-0 bottom-5 z-20 flex justify-center px-4 transition-[opacity,transform] duration-200 lg:ps-[232px]',
          dirty || saving ? 'translate-y-0 opacity-100' : 'translate-y-3 opacity-0',
        )}
        aria-hidden={!dirty && !saving}
      >
        <div className="pointer-events-auto flex items-center gap-4 rounded-[12px] bg-surface py-1.5 ps-4 pe-1.5 shadow-pop">
          <span className="flex items-center gap-2 text-[13px] text-fg-2">
            <span className="size-1.5 rounded-full bg-amber-500" />
            {t.agentSetup.unsaved}
          </span>
          <div className="flex gap-1.5">
            <Button variant="ghost" onClick={() => setForm(initial)} disabled={saving || !dirty} tabIndex={dirty ? 0 : -1}>
              {t.agentSetup.discard}
            </Button>
            <Button
              type="submit"
              loading={saving}
              icon={<Save />}
              disabled={!dirty || !form.name.trim()}
              tabIndex={dirty ? 0 : -1}
            >
              {t.common.saveChanges}
            </Button>
          </div>
        </div>
      </div>
      )}
    </form>
  )
}

function Hint({ children }: { children: ReactNode }) {
  return (
    <div className="flex items-start gap-2.5 rounded-[8px] border border-amber-500/25 bg-amber-500/[0.06] px-3 py-2.5 text-[13px] text-amber-800 dark:text-amber-200">
      <Info className="mt-0.5 size-4 shrink-0" />
      <p>{children}</p>
    </div>
  )
}
