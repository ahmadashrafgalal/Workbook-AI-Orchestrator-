import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Bot,
  BrainCircuit,
  Check,
  KeyRound,
  Library,
  Plus,
} from "lucide-react";
import { useI18n } from "../i18n";
import { useAuth } from "../context/auth";
import { useApi } from "../lib/useApi";
import type { Agent, Stats } from "../lib/types";
import { cn, fmt, formatDate } from "../lib/utils";
import { PageHeader } from "../components/ui/PageHeader";
import { Card, CardHeader } from "../components/ui/Card";
import { Skeleton } from "../components/ui/Spinner";
import { ButtonLink } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { AgentGlyph } from "../components/ui/AgentGlyph";

function lastSevenDays(usage: Stats["usage_7d"]) {
  const byDay = new Map(usage.map((u) => [u.day, u]));
  return Array.from({ length: 7 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() - (6 - i));
    const key = d.toISOString().slice(0, 10);
    return {
      date: d,
      messages: byDay.get(key)?.messages ?? 0,
      tokens: byDay.get(key)?.tokens ?? 0,
    };
  });
}

function compact(n: number, locale: string) {
  return new Intl.NumberFormat(locale, {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(n);
}

function Metric({
  label,
  value,
  sub,
  to,
  loading,
}: {
  label: string;
  value?: number;
  sub?: string;
  to: string;
  loading: boolean;
}) {
  return (
    <Link
      to={to}
      className="group block px-5 py-4 transition-colors outline-none hover:bg-surface-2/60 focus-visible:bg-surface-2"
    >
      <div className="flex items-center justify-between text-[12.5px] text-muted">
        {label}
        <ArrowRight className="size-3.5 opacity-0 transition-opacity group-hover:opacity-100 rtl:-scale-x-100" />
      </div>
      <div className="mt-1.5 text-[26px] leading-8 font-semibold tracking-tight text-fg tabular-nums">
        {loading ? <Skeleton className="my-1 h-6 w-10" /> : (value ?? "—")}
      </div>
      {sub && (
        <div className="mt-0.5 truncate text-[12px] text-subtle">{sub}</div>
      )}
    </Link>
  );
}

function UsageChart({ stats, locale }: { stats: Stats; locale: string }) {
  const { t } = useI18n();
  const days = lastSevenDays(stats.usage_7d);
  const max = Math.max(1, ...days.map((d) => d.messages));
  const totalMessages = days.reduce((a, d) => a + d.messages, 0);
  const totalTokens = days.reduce((a, d) => a + d.tokens, 0);
  const dayFmt = new Intl.DateTimeFormat(locale, { weekday: "short" });

  return (
    <div className="px-5 pb-5">
      <div className="flex gap-8">
        <div>
          <div className="text-[12px] text-muted">{t.overview.messages}</div>
          <div className="text-[20px] font-semibold text-fg tabular-nums">
            {compact(totalMessages, locale)}
          </div>
        </div>
        <div>
          <div className="text-[12px] text-muted">{t.overview.tokens}</div>
          <div className="text-[20px] font-semibold text-fg tabular-nums">
            {compact(totalTokens, locale)}
          </div>
        </div>
        <div>
          <div className="text-[12px] text-muted">
            {t.overview.apiConversations}
          </div>
          <div className="text-[20px] font-semibold text-fg tabular-nums">
            {stats.api_conversations_7d}
          </div>
        </div>
      </div>
      <div
        className="mt-5 flex h-36 items-end gap-2"
        role="img"
        aria-label={t.overview.activity}
      >
        {days.map((d) => (
          <div
            key={d.date.toISOString()}
            className="group flex h-full flex-1 flex-col items-center justify-end gap-2"
          >
            <div className="relative flex w-full flex-1 items-end">
              <div
                className={cn(
                  "w-full rounded-t-[4px] transition-colors",
                  d.messages
                    ? "bg-brand-500/85 group-hover:bg-brand-500"
                    : "bg-surface-3",
                )}
                style={{
                  height: d.messages
                    ? `${Math.max(6, (d.messages / max) * 100)}%`
                    : "3px",
                }}
              />
              {d.messages > 0 && (
                <div className="pointer-events-none absolute -top-7 left-1/2 -translate-x-1/2 rounded-[6px] bg-fg px-1.5 py-0.5 text-[11px] whitespace-nowrap text-surface opacity-0 transition-opacity group-hover:opacity-100">
                  {d.messages} · {compact(d.tokens, locale)}
                </div>
              )}
            </div>
            <span className="text-[11px] text-subtle">
              {dayFmt.format(d.date)}
            </span>
          </div>
        ))}
      </div>
      {totalMessages === 0 && (
        <p className="mt-3 text-center text-[12.5px] text-muted">
          {t.overview.noActivity}
        </p>
      )}
    </div>
  );
}

export function OverviewPage() {
  const { t, locale } = useI18n();
  const { user, can } = useAuth();
  const navigate = useNavigate();
  const stats = useApi<Stats>("/api/stats");
  const agents = useApi<Agent[]>("/api/agents");
  const s = stats.data;
  const loading = stats.loading && !s;

  const hasKey = (agents.data ?? []).some((a) => a.api_key_count > 0);
  const steps = [
    {
      title: t.overview.step1,
      desc: t.overview.step1Desc,
      to: "/models",
      done: !!s && s.chat_models > 0 && s.embedding_models > 0,
      icon: BrainCircuit,
    },
    {
      title: t.overview.step2,
      desc: t.overview.step2Desc,
      to: "/knowledge",
      done: !!s && s.knowledge_bases > 0,
      icon: Library,
    },
    {
      title: t.overview.step3,
      desc: t.overview.step3Desc,
      to: "/agents",
      done: !!s && s.agents > 0,
      icon: Bot,
    },
    {
      title: t.overview.step4,
      desc: t.overview.step4Desc,
      to: agents.data?.[0] ? `/agents/${agents.data[0].id}?tab=api` : "/agents",
      done: hasKey,
      icon: KeyRound,
    },
  ];
  const doneCount = steps.filter((x) => x.done).length;
  const setupComplete = doneCount === steps.length;

  const recent = [...(agents.data ?? [])]
    .sort((a, b) =>
      (b.updated_at ?? b.created_at).localeCompare(
        a.updated_at ?? a.created_at,
      ),
    )
    .slice(0, 6);

  return (
    <div className="space-y-6">
      <PageHeader
        title={fmt(t.overview.welcome, {
          name: user?.name.split(" ")[0] ?? "",
        })}
        description={t.overview.subtitle}
        actions={
          can("agents:manage") ? (
            <ButtonLink to="/agents?new=1" icon={<Plus />}>
              {t.agents.new}
            </ButtonLink>
          ) : undefined
        }
      />

      {/* KPI strip */}
      <Card className="grid grid-cols-2 divide-line overflow-hidden max-lg:[&>*:nth-child(n+3)]:border-t max-lg:[&>*:nth-child(n+3)]:border-line lg:grid-cols-4 lg:divide-x rtl:lg:divide-x-reverse [&>*:nth-child(even)]:border-s [&>*:nth-child(even)]:border-line lg:[&>*]:border-s-0">
        <Metric
          label={t.overview.stats.agents}
          value={s?.agents}
          to="/agents"
          loading={loading}
        />
        <Metric
          label={t.overview.stats.knowledge_bases}
          value={s?.knowledge_bases}
          sub={s ? fmt(t.overview.docsSub, { n: s.documents }) : undefined}
          to="/knowledge"
          loading={loading}
        />
        <Metric
          label={t.overview.models}
          value={s ? s.chat_models + s.embedding_models : undefined}
          sub={
            s
              ? fmt(t.overview.modelsSub, {
                  chat: s.chat_models,
                  embed: s.embedding_models,
                })
              : undefined
          }
          to="/models"
          loading={loading}
        />
        <Metric
          label={t.overview.stats.conversations}
          value={s?.conversations}
          sub={
            s
              ? fmt(t.overview.convSub, { n: s.api_conversations_7d })
              : undefined
          }
          to="/agents"
          loading={loading}
        />
      </Card>

      <div
        className={cn(
          "grid gap-6",
          !setupComplete && "xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]",
        )}
      >
        <Card>
          <CardHeader
            title={t.overview.activity}
            description={t.overview.last7}
          />
          {s ? (
            <UsageChart stats={s} locale={locale} />
          ) : (
            <div className="px-5 pb-5">
              <Skeleton className="h-44 w-full" />
            </div>
          )}
        </Card>

        {!setupComplete && (
          <Card>
            <CardHeader
              title={t.overview.quickStart}
              description={t.overview.quickStartSubtitle}
              actions={
                <span className="text-[12px] text-muted tabular-nums">
                  {doneCount}/{steps.length}
                </span>
              }
            />
            <ol className="px-2 pb-2">
              {steps.map((step, i) => (
                <li key={step.title}>
                  <Link
                    to={step.to}
                    className="group flex items-start gap-3 rounded-[8px] px-3 py-2.5 transition-colors outline-none hover:bg-surface-2 focus-visible:bg-surface-2"
                  >
                    <span
                      className={cn(
                        "mt-px flex size-5 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold",
                        step.done
                          ? "bg-brand-500 text-white"
                          : "border border-line-strong text-muted",
                      )}
                    >
                      {step.done ? (
                        <Check className="size-3" strokeWidth={3} />
                      ) : (
                        i + 1
                      )}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span
                        className={cn(
                          "block text-[13.5px] font-medium",
                          step.done ? "text-muted line-through" : "text-fg",
                        )}
                      >
                        {step.title}
                      </span>
                      {!step.done && (
                        <span className="block text-[12.5px] text-muted">
                          {step.desc}
                        </span>
                      )}
                    </span>
                    {!step.done && (
                      <ArrowRight className="mt-0.5 size-4 shrink-0 text-subtle transition-colors group-hover:text-fg rtl:-scale-x-100" />
                    )}
                  </Link>
                </li>
              ))}
            </ol>
          </Card>
        )}
      </div>

      {/* Recent agents */}
      <Card className="overflow-hidden">
        <CardHeader
          title={t.overview.recentAgents}
          actions={
            <Link
              to="/agents"
              className="text-[12.5px] font-medium text-muted transition-colors hover:text-fg"
            >
              {t.overview.viewAll}
            </Link>
          }
        />
        {agents.loading && !agents.data ? (
          <div className="space-y-3 px-5 pb-5">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-9 w-full" />
            ))}
          </div>
        ) : recent.length === 0 ? (
          <EmptyState
            compact
            icon={<Bot />}
            title={t.overview.noAgents}
            description={t.overview.noAgentsDesc}
          />
        ) : (
          <div className="overflow-x-auto border-t border-line">
            <table className="wb-table">
              <thead>
                <tr>
                  <th>{t.overview.colAgent}</th>
                  <th className="max-sm:hidden">{t.overview.colModel}</th>
                  <th className="max-md:hidden">{t.overview.colKnowledge}</th>
                  <th className="max-md:hidden">{t.overview.colKeys}</th>
                  <th className="text-end">{t.overview.colUpdated}</th>
                </tr>
              </thead>
              <tbody>
                {recent.map((a) => (
                  <tr
                    key={a.id}
                    className="cursor-pointer"
                    onClick={() => navigate(`/agents/${a.id}`)}
                  >
                    <td>
                      <Link
                        to={`/agents/${a.id}`}
                        className="flex items-center gap-2.5 outline-none"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <AgentGlyph name={a.name} size="sm" />
                        <span className="truncate font-medium text-fg">
                          <bdi>{a.name}</bdi>
                        </span>
                      </Link>
                    </td>
                    <td className="text-fg-2 max-sm:hidden">
                      {a.model_label ?? (
                        <span className="text-subtle">{t.agents.noModel}</span>
                      )}
                    </td>
                    <td className="text-fg-2 tabular-nums max-md:hidden">
                      {a.knowledge_base_ids.length}
                    </td>
                    <td className="text-fg-2 tabular-nums max-md:hidden">
                      {a.api_key_count}
                    </td>
                    <td className="text-end text-muted">
                      {formatDate(a.updated_at, locale)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
