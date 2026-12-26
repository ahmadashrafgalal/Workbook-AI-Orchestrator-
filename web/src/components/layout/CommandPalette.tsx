import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Bot,
  BrainCircuit,
  CornerDownLeft,
  Languages,
  LayoutDashboard,
  Library,
  Plus,
  ScanText,
  ScrollText,
  Search,
  Settings,
  SunMoon,
} from "lucide-react";
import { useI18n } from "../../i18n";
import { useAuth } from "../../context/auth";
import { useTheme } from "../../context/theme";
import { api } from "../../lib/api";
import type { Agent, KnowledgeBase } from "../../lib/types";
import type { DocProject } from "../../lib/documents";
import { cn } from "../../lib/utils";
import { AgentGlyph } from "../ui/AgentGlyph";

type Command = {
  id: string;
  group: string;
  label: string;
  hint?: string;
  icon: ReactNode;
  run: () => void;
};

export function isMac() {
  return (
    typeof navigator !== "undefined" &&
    /mac|iphone|ipad/i.test(navigator.platform || navigator.userAgent)
  );
}

/** ⌘K / Ctrl+K launcher: jump to any page, agent or knowledge base, or run a common action. */
export function CommandPalette({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { t, toggleLang } = useI18n();
  const { can } = useAuth();
  const { toggle } = useTheme();
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [kbs, setKbs] = useState<KnowledgeBase[]>([]);
  const [docProjects, setDocProjects] = useState<DocProject[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setActive(0);
    const ctrl = new AbortController();
    api.get<Agent[]>("/api/agents", ctrl.signal).then(setAgents, () => {});
    api
      .get<KnowledgeBase[]>("/api/knowledge", ctrl.signal)
      .then(setKbs, () => {});
    if (can("documents:manage")) {
      api
        .get<DocProject[]>("/api/documents/projects", ctrl.signal)
        .then(setDocProjects, () => {});
    }
    requestAnimationFrame(() => inputRef.current?.focus());
    return () => ctrl.abort();
  }, [open, can]);

  const commands = useMemo<Command[]>(() => {
    const go = (to: string) => () => navigate(to);
    const icon = (I: typeof Bot) => <I className="size-4" />;
    const list: Command[] = [
      {
        id: "p-overview",
        group: t.palette.pages,
        label: t.nav.overview,
        icon: icon(LayoutDashboard),
        run: go("/"),
      },
      {
        id: "p-agents",
        group: t.palette.pages,
        label: t.nav.agents,
        icon: icon(Bot),
        run: go("/agents"),
      },
      {
        id: "p-knowledge",
        group: t.palette.pages,
        label: t.nav.knowledge,
        icon: icon(Library),
        run: go("/knowledge"),
      },
      ...(can("documents:manage")
        ? [
            {
              id: "p-documents",
              group: t.palette.pages,
              label: t.nav.documents,
              icon: icon(ScanText),
              run: go("/documents"),
            },
          ]
        : []),
      {
        id: "p-models",
        group: t.palette.pages,
        label: t.nav.models,
        icon: icon(BrainCircuit),
        run: go("/models"),
      },
      ...(can("audit:view")
        ? [
            {
              id: "p-audit",
              group: t.palette.pages,
              label: t.nav.audit,
              icon: icon(ScrollText),
              run: go("/audit"),
            },
          ]
        : []),
      {
        id: "p-settings",
        group: t.palette.pages,
        label: t.nav.settings,
        icon: icon(Settings),
        run: go("/settings"),
      },
      ...agents.map((a) => ({
        id: `a-${a.id}`,
        group: t.palette.agents,
        label: a.name,
        hint: a.model_label ?? undefined,
        icon: <AgentGlyph name={a.name} size="sm" />,
        run: go(`/agents/${a.id}`),
      })),
      ...kbs.map((k) => ({
        id: `k-${k.id}`,
        group: t.palette.knowledge,
        label: k.name,
        hint: `${k.document_count}`,
        icon: icon(Library),
        run: go(`/knowledge/${k.id}`),
      })),
      ...docProjects.map((p) => ({
        id: `d-${p.id}`,
        group: t.palette.documents,
        label: p.name,
        hint: p.slug,
        icon: icon(ScanText),
        run: go(`/documents/${p.id}`),
      })),
      ...(can("agents:manage")
        ? [
            {
              id: "x-agent",
              group: t.palette.actions,
              label: t.palette.newAgent,
              icon: icon(Plus),
              run: go("/agents?new=1"),
            },
          ]
        : []),
      ...(can("knowledge:manage")
        ? [
            {
              id: "x-kb",
              group: t.palette.actions,
              label: t.palette.newKnowledge,
              icon: icon(Plus),
              run: go("/knowledge?new=1"),
            },
          ]
        : []),
      ...(can("documents:manage")
        ? [
            {
              id: "x-documents",
              group: t.palette.actions,
              label: t.palette.newDocuments,
              icon: icon(Plus),
              run: go("/documents?new=1"),
            },
          ]
        : []),
      {
        id: "x-theme",
        group: t.palette.actions,
        label: t.palette.toggleTheme,
        icon: icon(SunMoon),
        run: toggle,
      },
      {
        id: "x-lang",
        group: t.palette.actions,
        label: t.palette.switchLanguage,
        icon: icon(Languages),
        run: toggleLang,
      },
    ];
    return list;
  }, [agents, kbs, docProjects, can, navigate, t, toggle, toggleLang]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands;
    return commands.filter(
      (c) =>
        c.label.toLowerCase().includes(q) || c.group.toLowerCase().includes(q),
    );
  }, [commands, query]);

  useEffect(() => setActive(0), [query]);

  useEffect(() => {
    listRef.current
      ?.querySelector<HTMLElement>(`[data-index="${active}"]`)
      ?.scrollIntoView({ block: "nearest" });
  }, [active]);

  if (!open) return null;

  const run = (cmd: Command | undefined) => {
    if (!cmd) return;
    onClose();
    cmd.run();
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => Math.min(i + 1, filtered.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      run(filtered[active]);
    } else if (e.key === "Escape") {
      e.preventDefault();
      onClose();
    }
  };

  let lastGroup = "";
  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center px-4 pt-[12vh]"
      role="dialog"
      aria-modal="true"
    >
      <div
        className="absolute inset-0 animate-fade-in bg-black/25 dark:bg-black/55"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        className="relative w-full max-w-[600px] animate-pop-in overflow-hidden rounded-[14px] bg-surface shadow-pop"
        onKeyDown={onKeyDown}
      >
        <div className="flex items-center gap-2.5 border-b border-line px-4">
          <Search className="size-4 shrink-0 text-muted" />
          <input
            ref={inputRef}
            dir="auto"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t.palette.placeholder}
            className="h-12 w-full bg-transparent text-[14.5px] text-fg outline-none placeholder:text-subtle"
            role="combobox"
            aria-expanded="true"
            aria-controls="wb-palette-list"
            aria-activedescendant={
              filtered[active] ? `wb-cmd-${filtered[active].id}` : undefined
            }
          />
          <kbd className="wb-kbd">Esc</kbd>
        </div>
        <div
          ref={listRef}
          id="wb-palette-list"
          role="listbox"
          className="max-h-[min(420px,60vh)] overflow-y-auto p-1.5"
        >
          {filtered.length === 0 && (
            <p className="px-3 py-10 text-center text-[13px] text-muted">
              {t.palette.empty}
            </p>
          )}
          {filtered.map((cmd, i) => {
            const header = cmd.group !== lastGroup;
            lastGroup = cmd.group;
            return (
              <div key={cmd.id}>
                {header && (
                  <div className="px-2.5 pt-2.5 pb-1 text-[11.5px] font-medium text-subtle">
                    {cmd.group}
                  </div>
                )}
                <button
                  type="button"
                  id={`wb-cmd-${cmd.id}`}
                  role="option"
                  aria-selected={i === active}
                  data-index={i}
                  onMouseMove={() => setActive(i)}
                  onClick={() => run(cmd)}
                  className={cn(
                    "flex h-9 w-full items-center gap-2.5 rounded-[8px] px-2.5 text-start text-[13.5px] text-fg-2",
                    i === active && "bg-surface-2 text-fg",
                  )}
                >
                  <span className="flex size-5 shrink-0 items-center justify-center text-muted">
                    {cmd.icon}
                  </span>
                  <span className="min-w-0 flex-1 truncate" dir="auto">
                    {cmd.label}
                  </span>
                  {cmd.hint && (
                    <span className="shrink-0 text-[12px] text-subtle">
                      {cmd.hint}
                    </span>
                  )}
                  {i === active && (
                    <ArrowRight className="size-3.5 shrink-0 text-muted rtl:-scale-x-100" />
                  )}
                </button>
              </div>
            );
          })}
        </div>
        <div className="flex items-center gap-4 border-t border-line bg-surface-2/50 px-4 py-2 text-[11.5px] text-muted">
          <span className="flex items-center gap-1.5">
            <kbd className="wb-kbd">↑</kbd>
            <kbd className="wb-kbd">↓</kbd>
            {t.palette.navigate}
          </span>
          <span className="flex items-center gap-1.5">
            <kbd className="wb-kbd">
              <CornerDownLeft className="size-3" />
            </kbd>
            {t.palette.select}
          </span>
        </div>
      </div>
    </div>
  );
}
