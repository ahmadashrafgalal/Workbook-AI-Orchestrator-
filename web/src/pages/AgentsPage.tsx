import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  Bot,
  BrainCircuit,
  KeyRound,
  Library,
  Plus,
  Search,
} from "lucide-react";
import { useI18n } from "../i18n";
import { useAuth } from "../context/auth";
import { useApi } from "../lib/useApi";
import { api } from "../lib/api";
import type { Agent } from "../lib/types";
import { errorMessage, formatDate } from "../lib/utils";
import { PageHeader } from "../components/ui/PageHeader";
import { Button } from "../components/ui/Button";
import { Skeleton } from "../components/ui/Spinner";
import { Card } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { EmptyState, ErrorState } from "../components/ui/EmptyState";
import { Modal } from "../components/ui/Modal";
import { Field, Input, Textarea } from "../components/ui/Field";
import { useToast } from "../components/ui/Toast";
import { AgentGlyph } from "../components/ui/AgentGlyph";

export function AgentsPage() {
  const { t, locale } = useI18n();
  const { can } = useAuth();
  const canManage = can("agents:manage");
  const { data, loading, error, reload } = useApi<Agent[]>("/api/agents");
  const [params, setParams] = useSearchParams();
  const [creating, setCreating] = useState(
    params.get("new") === "1" && canManage,
  );
  const [query, setQuery] = useState("");
  const navigate = useNavigate();

  useEffect(() => {
    if (params.get("new") === "1") {
      setCreating(canManage);
      params.delete("new");
      setParams(params, { replace: true });
    }
  }, [params, setParams, canManage]);

  const agents = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = [...(data ?? [])].sort((a, b) =>
      b.updated_at.localeCompare(a.updated_at),
    );
    if (!q) return list;
    return list.filter(
      (a) =>
        a.name.toLowerCase().includes(q) ||
        a.description.toLowerCase().includes(q),
    );
  }, [data, query]);

  return (
    <div>
      <PageHeader
        title={t.agents.title}
        description={t.agents.subtitle}
        actions={
          canManage ? (
            <Button icon={<Plus />} onClick={() => setCreating(true)}>
              {t.agents.new}
            </Button>
          ) : undefined
        }
      />

      {loading && !data ? (
        <Card className="space-y-3 p-4">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-10 w-full" />
          ))}
        </Card>
      ) : error ? (
        <ErrorState
          message={error}
          onRetry={reload}
          retryLabel={t.common.retry}
        />
      ) : (data ?? []).length === 0 ? (
        <EmptyState
          icon={<Bot />}
          title={t.agents.emptyTitle}
          description={t.agents.emptyDesc}
          action={
            canManage ? (
              <Button icon={<Plus />} onClick={() => setCreating(true)}>
                {t.agents.new}
              </Button>
            ) : undefined
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="flex items-center gap-3 border-b border-line px-3 py-2.5">
            <div className="relative w-full max-w-xs">
              <Search className="pointer-events-none absolute start-2.5 top-1/2 size-3.5 -translate-y-1/2 text-subtle" />
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t.agents.searchPlaceholder}
                className="h-7 border-transparent bg-surface-2/70 ps-8 shadow-none hover:border-line focus:bg-surface"
                aria-label={t.common.search}
              />
            </div>
            <span className="ms-auto text-[12px] whitespace-nowrap text-muted tabular-nums">
              {agents.length} / {data?.length ?? 0}
            </span>
          </div>
          {agents.length === 0 ? (
            <p className="py-12 text-center text-[13px] text-muted">
              {t.common.noResults}
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="wb-table">
                <thead>
                  <tr>
                    <th className="w-[42%]">{t.overview.colAgent}</th>
                    <th className="max-sm:hidden">{t.overview.colModel}</th>
                    <th className="max-md:hidden">{t.overview.colKnowledge}</th>
                    <th className="max-md:hidden">{t.overview.colKeys}</th>
                    <th className="text-end max-sm:hidden">{t.overview.colUpdated}</th>
                  </tr>
                </thead>
                <tbody>
                  {agents.map((a) => (
                    <tr
                      key={a.id}
                      className="cursor-pointer"
                      onClick={() => navigate(`/agents/${a.id}`)}
                    >
                      <td className="py-2.5">
                        <Link
                          to={`/agents/${a.id}`}
                          onClick={(e) => e.stopPropagation()}
                          className="flex items-center gap-3 outline-none focus-visible:underline"
                        >
                          <AgentGlyph name={a.name} />
                          <span className="min-w-0">
                            <span className="block truncate font-medium text-fg">
                              <bdi>{a.name}</bdi>
                            </span>
                            <span className="block max-w-md truncate text-[12.5px] text-muted">
                              <bdi>{a.description || "—"}</bdi>
                            </span>
                          </span>
                        </Link>
                      </td>
                      <td className="max-sm:hidden">
                        {a.model_label ? (
                          <span className="inline-flex items-center gap-1.5 text-fg-2">
                            <BrainCircuit className="size-3.5 text-subtle" />
                            {a.model_label}
                          </span>
                        ) : (
                          <Badge tone="warning" dot>
                            {t.agents.noModel}
                          </Badge>
                        )}
                      </td>
                      <td className="max-md:hidden">
                        <span className="inline-flex items-center gap-1.5 text-fg-2 tabular-nums">
                          <Library className="size-3.5 text-subtle" />
                          {a.knowledge_base_ids.length}
                        </span>
                      </td>
                      <td className="max-md:hidden">
                        <span className="inline-flex items-center gap-1.5 text-fg-2 tabular-nums">
                          <KeyRound className="size-3.5 text-subtle" />
                          {a.api_key_count}
                        </span>
                      </td>
                      <td className="text-end whitespace-nowrap text-muted">
                        {formatDate(a.updated_at, locale)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {canManage && (
        <CreateAgentModal open={creating} onClose={() => setCreating(false)} />
      )}
    </div>
  );
}

function CreateAgentModal({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const toast = useToast();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (open) {
      setName("");
      setDescription("");
      setBusy(false);
    }
  }, [open]);

  const submit = async () => {
    if (!name.trim() || busy) return;
    setBusy(true);
    try {
      const agent = await api.post<Agent>("/api/agents", {
        name: name.trim(),
        description: description.trim(),
      });
      toast.success(t.agents.created);
      onClose();
      navigate(`/agents/${agent.id}`);
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      locked={busy}
      title={t.agents.createTitle}
      description={t.agents.createDesc}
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
      <Field label={t.common.name}>
        {(id) => (
          <Input
            id={id}
            value={name}
            maxLength={120}
            onChange={(e) => setName(e.target.value)}
            placeholder={t.agents.namePlaceholder}
            required
          />
        )}
      </Field>
      <Field label={t.common.description} optional={t.common.optional}>
        {(id) => (
          <Textarea
            id={id}
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder={t.agents.descPlaceholder}
          />
        )}
      </Field>
    </Modal>
  );
}
