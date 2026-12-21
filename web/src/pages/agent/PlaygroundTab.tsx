import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import {
  ArrowUp,
  CircleAlert,
  History,
  MessageSquarePlus,
  PanelLeftClose,
  PanelLeftOpen,
  Square,
  Trash2,
} from "lucide-react";
import { useI18n } from "../../i18n";
import { useApi } from "../../lib/useApi";
import { api, streamSSE } from "../../lib/api";
import type { Agent, Citation, Conversation, Message } from "../../lib/types";
import { cn, errorMessage, fmt, formatDateTime } from "../../lib/utils";
import { Markdown } from "../../components/chat/Markdown";
import { Sources } from "../../components/chat/Sources";
import { CopyButton } from "../../components/ui/CopyButton";
import { Skeleton, Spinner } from "../../components/ui/Spinner";
import { ConfirmDialog } from "../../components/ui/ConfirmDialog";
import { AgentGlyph } from "../../components/ui/AgentGlyph";
import { Badge } from "../../components/ui/Badge";
import { useToast } from "../../components/ui/Toast";

type ChatMessage = {
  key: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  pending?: boolean;
  error?: string;
  stopped?: boolean;
};

let keySeq = 0;
const nextKey = () => `m${++keySeq}`;

const fromServer = (m: Message): ChatMessage => ({
  key: m.id,
  role: m.role,
  content: m.content,
  citations: m.citations ?? [],
});

export function PlaygroundTab({ agent }: { agent: Agent }) {
  const { t, locale } = useI18n();
  const toast = useToast();
  const conversations = useApi<Conversation[]>(
    `/api/agents/${agent.id}/conversations`,
  );

  const [activeId, setActiveId] = useState<string | null>(null);
  const activeIdRef = useRef<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [showHistory, setShowHistory] = useState(
    () => window.matchMedia("(min-width: 768px)").matches,
  );
  const [toDelete, setToDelete] = useState<Conversation | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const setActive = (id: string | null) => {
    activeIdRef.current = id;
    setActiveId(id);
  };

  // Abort any in-flight stream when leaving the tab.
  useEffect(() => () => abortRef.current?.abort(), []);

  // Auto-scroll while the user is near the bottom.
  useLayoutEffect(() => {
    const el = scrollRef.current;
    if (el && stickToBottom.current) el.scrollTop = el.scrollHeight;
  }, [messages]);

  const onScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    stickToBottom.current =
      el.scrollHeight - el.scrollTop - el.clientHeight < 80;
  };

  // Auto-grow the composer.
  useLayoutEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }, [input]);

  const newChat = useCallback(() => {
    abortRef.current?.abort();
    setActive(null);
    setMessages([]);
    setInput("");
    inputRef.current?.focus();
    if (!window.matchMedia("(min-width: 768px)").matches) setShowHistory(false);
  }, []);

  const openConversation = async (conv: Conversation) => {
    if (conv.id === activeIdRef.current && !streaming) return;
    abortRef.current?.abort();
    setActive(conv.id);
    setMessages([]);
    setLoadingMessages(true);
    if (!window.matchMedia("(min-width: 768px)").matches) setShowHistory(false);
    try {
      const list = await api.get<Message[]>(
        `/api/conversations/${conv.id}/messages`,
      );
      if (activeIdRef.current !== conv.id) return;
      stickToBottom.current = true;
      setMessages(list.map(fromServer));
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err));
    } finally {
      setLoadingMessages(false);
    }
  };

  const patchMessage = (key: string, patch: (m: ChatMessage) => ChatMessage) =>
    setMessages((list) => list.map((m) => (m.key === key ? patch(m) : m)));

  const send = async () => {
    const text = input.trim();
    if (!text || streaming) return;
    const userKey = nextKey();
    const botKey = nextKey();
    stickToBottom.current = true;
    setMessages((list) => [
      ...list,
      { key: userKey, role: "user", content: text, citations: [] },
      {
        key: botKey,
        role: "assistant",
        content: "",
        citations: [],
        pending: true,
      },
    ]);
    setInput("");
    setStreaming(true);

    const ctrl = new AbortController();
    abortRef.current = ctrl;
    let streamFailed = false;

    try {
      await streamSSE(
        `/api/agents/${agent.id}/chat`,
        {
          message: text,
          ...(activeIdRef.current
            ? { conversation_id: activeIdRef.current }
            : {}),
        },
        (ev) => {
          switch (ev.type) {
            case "meta":
              if (ev.conversation_id) setActive(ev.conversation_id);
              patchMessage(botKey, (m) => ({
                ...m,
                citations: ev.citations ?? [],
              }));
              break;
            case "delta":
              patchMessage(botKey, (m) => ({
                ...m,
                content: m.content + ev.content,
              }));
              break;
            case "done":
              patchMessage(botKey, (m) => ({ ...m, pending: false }));
              break;
            case "error":
              streamFailed = true;
              patchMessage(botKey, (m) => ({
                ...m,
                pending: false,
                error: ev.message,
              }));
              break;
          }
        },
        ctrl.signal,
      );
      if (!streamFailed)
        patchMessage(botKey, (m) => ({ ...m, pending: false }));
    } catch (err) {
      if (ctrl.signal.aborted) {
        patchMessage(botKey, (m) => ({ ...m, pending: false, stopped: true }));
      } else {
        patchMessage(botKey, (m) => ({
          ...m,
          pending: false,
          error: errorMessage(err),
        }));
      }
    } finally {
      if (abortRef.current === ctrl) abortRef.current = null;
      setStreaming(false);
      void conversations.reload();
    }
  };

  const stop = () => abortRef.current?.abort();

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send();
    }
  };

  const deleteConversation = async () => {
    if (!toDelete) return;
    try {
      await api.del(`/api/conversations/${toDelete.id}`);
      if (toDelete.id === activeIdRef.current) newChat();
      conversations.setData((list) =>
        list?.filter((c) => c.id !== toDelete.id),
      );
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err));
      throw err;
    }
  };

  const convList = conversations.data ?? [];

  return (
    <div className="relative flex h-[calc(100dvh-15rem)] min-h-[520px] overflow-hidden rounded-[10px] border border-line bg-surface">
      {/* History sidebar */}
      {showHistory && (
        <div
          className="absolute inset-0 z-10 bg-black/25 md:hidden"
          onClick={() => setShowHistory(false)}
          aria-hidden="true"
        />
      )}
      <aside
        className={cn(
          "z-20 flex w-72 shrink-0 flex-col border-e border-line bg-bg/60 max-md:absolute max-md:inset-y-0 max-md:start-0 max-md:bg-surface max-md:shadow-pop md:w-60",
          !showHistory && "hidden",
        )}
      >
        <div className="flex items-center gap-2 p-3">
          <button
            type="button"
            onClick={newChat}
            className="flex h-8 flex-1 items-center gap-2 rounded-[8px] border border-line-strong/70 bg-surface px-2.5 text-[13px] font-medium text-fg shadow-[0_1px_0_rgb(0_0_0/0.03)] transition-colors hover:bg-surface-2 dark:border-line-strong"
          >
            <MessageSquarePlus className="size-4" />
            {t.playground.newChat}
          </button>
          <button
            type="button"
            onClick={() => setShowHistory(false)}
            className="inline-flex size-8 items-center justify-center rounded-[8px] text-muted hover:bg-surface-3 hover:text-fg"
            aria-label={t.playground.hideHistory}
            title={t.playground.hideHistory}
          >
            <PanelLeftClose className="size-4 rtl:-scale-x-100" />
          </button>
        </div>
        <div className="flex items-center gap-2 px-4 pt-2 pb-1.5 text-[11.5px] font-medium text-subtle">
          <History className="size-3.5" />
          {t.playground.history}
        </div>
        <div className="flex-1 overflow-y-auto px-2 pb-3">
          {conversations.loading && !conversations.data ? (
            <div className="space-y-2 px-2">
              {[0, 1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-11 w-full" />
              ))}
            </div>
          ) : convList.length === 0 ? (
            <p className="px-3 py-6 text-center text-[13px] text-muted">
              {t.playground.noHistory}
            </p>
          ) : (
            <ul className="space-y-0.5">
              {convList.map((c) => (
                <li key={c.id} className="group relative">
                  <button
                    type="button"
                    onClick={() => void openConversation(c)}
                    className={cn(
                      "w-full rounded-[8px] px-2.5 py-1.5 pe-9 text-start transition-colors",
                      c.id === activeId
                        ? "bg-surface text-fg shadow-[0_1px_2px_rgb(0_0_0/0.05),0_0_0_1px_var(--wb-line)] dark:bg-surface-2"
                        : "text-fg-2 hover:bg-surface-3/60",
                    )}
                  >
                    <span
                      className="block truncate text-[13px] font-medium"
                      dir="auto"
                    >
                      {c.title || t.playground.untitled}
                    </span>
                    <span className="mt-0.5 flex items-center gap-1.5 text-[11.5px] text-muted">
                      {formatDateTime(c.created_at, locale)}
                      {c.source === "api" && (
                        <Badge
                          tone="neutral"
                          className="h-4 px-1 text-[10.5px]"
                        >
                          {t.playground.apiSource}
                        </Badge>
                      )}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setToDelete(c)}
                    className="absolute end-1.5 top-1/2 inline-flex size-7 -translate-y-1/2 items-center justify-center rounded-md text-subtle opacity-0 transition-opacity group-hover:opacity-100 hover:bg-red-50 hover:text-red-600 focus-visible:opacity-100 dark:hover:bg-red-500/10"
                    aria-label={t.playground.deleteConversation}
                    title={t.playground.deleteConversation}
                  >
                    <Trash2 className="size-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </aside>

      {/* Chat area */}
      <section className="flex min-w-0 flex-1 flex-col">
        <div className="flex h-12 shrink-0 items-center gap-2 border-b border-line px-3">
          {!showHistory && (
            <button
              type="button"
              onClick={() => setShowHistory(true)}
              className="inline-flex size-7 items-center justify-center rounded-[7px] text-muted hover:bg-surface-2 hover:text-fg"
              aria-label={t.playground.showHistory}
              title={t.playground.showHistory}
            >
              <PanelLeftOpen className="size-4 rtl:-scale-x-100" />
            </button>
          )}
          <span
            className="min-w-0 flex-1 truncate text-[13px] font-medium text-fg-2"
            dir="auto"
          >
            {(activeId && convList.find((c) => c.id === activeId)?.title) ||
              t.playground.newChat}
          </span>
          <button
            type="button"
            onClick={newChat}
            className="inline-flex h-7 items-center gap-1.5 rounded-[7px] px-2 text-[12.5px] font-medium text-muted hover:bg-surface-2 hover:text-fg"
          >
            <MessageSquarePlus className="size-4" />
            <span className="hidden sm:inline">{t.playground.newChat}</span>
          </button>
        </div>

        <div
          ref={scrollRef}
          onScroll={onScroll}
          className="flex-1 overflow-y-auto"
        >
          <div className="mx-auto w-full max-w-3xl space-y-6 px-4 py-6 sm:px-6">
            {!agent.model_id && (
              <div className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-3 text-[13px] text-amber-800 dark:border-amber-500/25 dark:bg-amber-500/10 dark:text-amber-200">
                <CircleAlert className="mt-0.5 size-4 shrink-0" />
                {t.playground.noModelWarning}
              </div>
            )}

            {loadingMessages ? (
              <div className="flex justify-center py-16 text-brand-500">
                <Spinner />
              </div>
            ) : messages.length === 0 ? (
              agent.welcome_message ? (
                <AssistantBubble name={agent.name}>
                  <Markdown content={agent.welcome_message} />
                </AssistantBubble>
              ) : (
                <div className="flex flex-col items-center py-16 text-center">
                  <AgentGlyph name={agent.name} size="lg" />
                  <h3
                    className="mt-4 text-[15px] font-semibold text-fg"
                    dir="auto"
                  >
                    {agent.name}
                  </h3>
                  <p className="mt-1 max-w-sm text-[13px] text-muted">
                    {t.playground.emptyDesc}
                  </p>
                </div>
              )
            ) : (
              messages.map((m) =>
                m.role === "user" ? (
                  <div key={m.key} className="flex justify-end">
                    <div
                      dir="auto"
                      className="max-w-[80%] rounded-[14px] bg-surface-2 px-3.5 py-2 text-[14px] leading-relaxed whitespace-pre-wrap text-fg ring-1 ring-line ring-inset"
                    >
                      {m.content}
                    </div>
                  </div>
                ) : (
                  <AssistantBubble key={m.key} name={agent.name}>
                    {m.pending && !m.content ? (
                      <span className="inline-flex items-center gap-2 text-[13px] text-muted">
                        <TypingDots />
                        {t.playground.thinking}
                      </span>
                    ) : (
                      <>
                        {m.content && <Markdown content={m.content} />}
                        {m.pending && (
                          <span className="ms-0.5 inline-block h-4 w-[3px] animate-blink rounded-full bg-fg align-middle" />
                        )}
                      </>
                    )}
                    {m.error && (
                      <div className="mt-2 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[13px] text-red-700 dark:border-red-500/25 dark:bg-red-500/10 dark:text-red-300">
                        <CircleAlert className="mt-0.5 size-4 shrink-0" />
                        {m.error}
                      </div>
                    )}
                    {m.stopped && (
                      <p className="mt-2 text-[12.5px] text-muted italic">
                        {t.playground.stopped}
                      </p>
                    )}
                    {!m.pending && <Sources citations={m.citations} />}
                    {!m.pending && m.content && (
                      <div className="mt-1 -ms-1.5 flex opacity-60 transition-opacity hover:opacity-100">
                        <CopyButton value={m.content} />
                      </div>
                    )}
                  </AssistantBubble>
                ),
              )
            )}
          </div>
        </div>

        {/* Composer */}
        <div className="shrink-0 bg-surface px-3 pt-1 pb-3 sm:px-4 sm:pb-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void send();
            }}
            className="mx-auto flex max-w-3xl items-end gap-2 rounded-[12px] border border-line-strong/80 bg-surface p-1.5 shadow-[0_1px_2px_rgb(0_0_0/0.04)] transition-[border-color,box-shadow] focus-within:border-line-strong focus-within:shadow-[0_0_0_3px_var(--wb-ring)] dark:border-line-strong"
          >
            <textarea
              ref={inputRef}
              dir="auto"
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder={fmt(t.playground.placeholder, { name: agent.name })}
              aria-label={fmt(t.playground.placeholder, { name: agent.name })}
              className="max-h-[200px] min-h-9 flex-1 resize-none bg-transparent px-2 py-1.5 text-[14px] leading-6 text-fg outline-none placeholder:text-subtle"
            />
            {streaming ? (
              <button
                type="button"
                onClick={stop}
                className="inline-flex size-8 shrink-0 items-center justify-center rounded-[8px] bg-fg text-surface transition-opacity hover:opacity-85"
                aria-label={t.playground.stop}
                title={t.playground.stop}
              >
                <Square className="size-3.5" fill="currentColor" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim()}
                className="inline-flex size-8 shrink-0 items-center justify-center rounded-[8px] bg-brand-500 text-white transition-colors hover:bg-brand-600 disabled:bg-surface-3 disabled:text-subtle"
                aria-label={t.playground.send}
                title={t.playground.send}
              >
                <ArrowUp className="size-4.5" strokeWidth={2.4} />
              </button>
            )}
          </form>
          <p className="mx-auto mt-2 hidden max-w-3xl text-center text-[11.5px] text-subtle sm:block">
            {t.playground.hint}
          </p>
        </div>
      </section>

      <ConfirmDialog
        open={toDelete !== null}
        onClose={() => setToDelete(null)}
        onConfirm={deleteConversation}
        title={t.playground.deleteConversation}
        description={t.playground.deleteConversationConfirm}
      />
    </div>
  );
}

function AssistantBubble({
  children,
  name,
}: {
  children: ReactNode;
  name: string;
}) {
  return (
    <div className="flex items-start gap-3">
      <span className="mt-0.5">
        <AgentGlyph name={name} size="sm" />
      </span>
      <div className="min-w-0 flex-1 text-[14px] text-fg">{children}</div>
    </div>
  );
}

function TypingDots() {
  return (
    <span className="inline-flex gap-1" aria-hidden="true">
      {[0, 150, 300].map((d) => (
        <span
          key={d}
          className="size-1.5 animate-bounce rounded-full bg-subtle"
          style={{ animationDelay: `${d}ms` }}
        />
      ))}
    </span>
  );
}
