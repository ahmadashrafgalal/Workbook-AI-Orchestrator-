import { useParams, useSearchParams } from "react-router-dom";
import {
  Bot,
  BrainCircuit,
  Code2,
  KeyRound,
  Library,
  MessageSquare,
  SlidersHorizontal,
  TriangleAlert,
} from "lucide-react";
import { useI18n } from "../../i18n";
import { useAuth } from "../../context/auth";
import { useApi } from "../../lib/useApi";
import type { Agent } from "../../lib/types";
import { Tabs } from "../../components/ui/Tabs";
import { PageLoader } from "../../components/ui/Spinner";
import { EmptyState, ErrorState } from "../../components/ui/EmptyState";
import { Button, ButtonLink } from "../../components/ui/Button";
import { useCrumb } from "../../components/layout/crumbs";
import { fmt } from "../../lib/utils";
import { Badge } from "../../components/ui/Badge";
import { AgentGlyph } from "../../components/ui/AgentGlyph";
import { SetupTab } from "./SetupTab";
import { PlaygroundTab } from "./PlaygroundTab";
import { ApiTab } from "./ApiTab";
import { DangerTab } from "./DangerTab";

type TabKey = "setup" | "playground" | "api" | "danger";
const TAB_KEYS: TabKey[] = ["setup", "playground", "api", "danger"];

export function AgentPage() {
  const { id = "" } = useParams();
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const { can } = useAuth();
  const canManage = can("agents:manage");
  const {
    data: agent,
    loading,
    error,
    errorStatus,
    reload,
    setData,
  } = useApi<Agent>(`/api/agents/${id}`);

  const raw = params.get("tab");
  const allowed = canManage ? TAB_KEYS : TAB_KEYS.filter((k) => k !== "danger");
  const tab: TabKey = allowed.includes(raw as TabKey)
    ? (raw as TabKey)
    : "setup";
  const setTab = (key: TabKey) => {
    const next = new URLSearchParams(params);
    next.set("tab", key);
    setParams(next, { replace: true });
  };

  useCrumb(agent?.name);

  if (loading && !agent) return <PageLoader />;
  if (error && !agent) {
    return errorStatus === 404 || errorStatus === 422 ? (
      <EmptyState
        icon={<Bot />}
        title={t.agents.notFound}
        action={<ButtonLink to="/agents">{t.common.back}</ButtonLink>}
      />
    ) : (
      <ErrorState
        message={error}
        onRetry={reload}
        retryLabel={t.common.retry}
      />
    );
  }
  if (!agent) return null;

  return (
    <div className="flex min-h-[calc(100dvh-8rem)] flex-col">
      <div className="mb-5 flex flex-wrap items-start gap-3.5">
        <AgentGlyph name={agent.name} size="lg" />
        <div className="min-w-0 flex-1">
          <h1
            className="truncate text-[20px] leading-7 font-semibold text-fg"
            dir="auto"
          >
            {agent.name}
          </h1>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] text-muted">
            {agent.model_label ? (
              <span className="inline-flex items-center gap-1.5">
                <BrainCircuit className="size-3.5" />
                {agent.model_label}
              </span>
            ) : (
              <Badge tone="warning" dot>
                {t.agents.noModel}
              </Badge>
            )}
            <span className="inline-flex items-center gap-1.5">
              <Library className="size-3.5" />
              {fmt(t.agents.kbCount, { n: agent.knowledge_base_ids.length })}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <KeyRound className="size-3.5" />
              {fmt(t.agents.keys, { n: agent.api_key_count })}
            </span>
            {agent.description && (
              <span
                className="max-w-md truncate border-s border-line ps-3"
                dir="auto"
              >
                {agent.description}
              </span>
            )}
          </div>
        </div>
        {tab !== "playground" && (
          <Button
            variant="secondary"
            icon={<MessageSquare />}
            onClick={() => setTab("playground")}
          >
            {t.agents.tabs.playground}
          </Button>
        )}
      </div>

      <Tabs<TabKey>
        className="mb-6"
        value={tab}
        onChange={setTab}
        items={[
          {
            key: "setup",
            label: t.agents.tabs.setup,
            icon: <SlidersHorizontal />,
          },
          {
            key: "playground",
            label: t.agents.tabs.playground,
            icon: <MessageSquare />,
          },
          { key: "api", label: t.agents.tabs.api, icon: <Code2 /> },
          ...(canManage
            ? [
                {
                  key: "danger" as const,
                  label: t.agents.tabs.danger,
                  icon: <TriangleAlert />,
                },
              ]
            : []),
        ]}
      />

      {tab === "setup" && (
        <SetupTab agent={agent} onSaved={setData} readOnly={!canManage} />
      )}
      {tab === "playground" && <PlaygroundTab agent={agent} />}
      {tab === "api" && <ApiTab agent={agent} />}
      {tab === "danger" && canManage && <DangerTab agent={agent} />}
    </div>
  );
}
