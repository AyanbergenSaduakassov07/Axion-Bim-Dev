import { ArrowLeft, ArrowUp, Check, Copy, MessageSquare, PanelLeft, RotateCcw, Sparkles, Square, SquarePen, Trash2 } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { ApiError, type CopilotAnswer } from "../api/client";
import { useCopilotAsk, useCopilotStatus, useProjects } from "../api/queries";
import { useT } from "../i18n";
import { Breadcrumb, Empty, ErrorState, Skeleton } from "../ui";
import { Answer, plainText } from "./Answer";
import { type Chat, historyOf, lastIndex, loadChats, type Msg, saveChats } from "./chats";
import { EGRESS_OFF, SUGGESTED } from "./CopilotPanel";

const newChat = (): Chat => ({ id: crypto.randomUUID(), title: "", updated: Date.now(), messages: [] });

/** Full-page chat over one project's stored results, laid out like familiar AI chat apps. */
export function CopilotChat() {
  const projectId = Number(useParams().projectId);
  return <ProjectChat key={projectId} projectId={projectId} />;
}

/** The chat body; `compact` lays it out for the workspace dock, `context` is prepended to each question there. */
export function ProjectChat({ projectId, compact = false, context }: { projectId: number; compact?: boolean; context?: string }) {
  const [params, setParams] = useSearchParams();
  const status = useCopilotStatus();
  const project = useProjects().data?.find((p) => p.id === projectId);
  const ask = useCopilotAsk(projectId);
  const { t } = useT();
  const [chats, setChats] = useState<Chat[]>(() => loadChats(projectId));
  const [activeId, setActiveId] = useState<string | null>(null);
  const [sidebar, setSidebar] = useState(!compact);
  const [pending, setPending] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const request = useRef(0); // stop bumps it so a late answer is dropped
  const active = chats.find((c) => c.id === activeId) ?? null;
  const initial = params.get("q");
  const [draft, setDraft] = useState(initial ?? "");
  const [consentedModel, setConsentedModel] = useState<string | null>(null);
  const [retryAt, setRetryAt] = useState<number | null>(null);
  const enabled = !status.isError && !!(status.data?.egress_enabled && status.data.available);
  const consent = enabled && consentedModel === status.data?.model;

  const changeDraft = (text: string) => {
    setDraft(text);
    setConsentedModel(null);
    setRetryAt(null);
  };
  const selectChat = (id: string | null) => {
    setActiveId(id);
    changeDraft("");
  };

  useEffect(() => {
    if (!initial) return;
    changeDraft(initial);
    setActiveId(null);
    setParams({}, { replace: true });
  }, [initial, setParams]);

  const update = (change: (prev: Chat[]) => Chat[]) =>
    setChats((prev) => {
      const next = change(prev);
      saveChats(projectId, next);
      return next;
    });

  const send = () => {
    const q = draft.trim();
    if (!q || !enabled || !consent || pending) return;
    const chat = active ?? newChat();
    const prior = retryAt === null ? chat.messages : chat.messages.slice(0, retryAt);
    changeDraft("");
    const asked: Chat = { ...chat, title: chat.title || q.slice(0, 60), updated: Date.now(), messages: [...prior, { role: "user", text: q }] };
    update((prev) => [asked, ...prev.filter((c) => c.id !== chat.id)]);
    setActiveId(chat.id);
    const append = (m: Msg) =>
      update((prev) => prev.map((c) => (c.id === chat.id ? { ...c, messages: [...c.messages, m], updated: Date.now() } : c)));
    const id = ++request.current;
    const done = (m: Msg) => {
      if (id !== request.current) return;
      setPending(false);
      append(m);
    };
    setPending(true);
    controller.current = new AbortController();
    // shortcut: CopilotQuery has no page-context fields, so the dock sends project/revision/element as a question prefix; add fields to the API when the copilot tools use them
    ask.mutate(
      { question: context ? `${context}\n\n${q}` : q, history: historyOf(prior), consent: true, signal: controller.current.signal },
      {
        onSuccess: (a) => done({ role: "assistant", answer: a }),
        onError: (e) => done({ role: "error", text: e instanceof ApiError && e.status === 403 ? t(EGRESS_OFF) : e.message }),
      },
    );
  };
  // Stop closes the connection (the browser cancels the fetch). shortcut: the sync FastAPI handler is not cancelled on
  // disconnect, so the server finishes the model call and discards it; upgrade to an async handler that checks request.is_disconnected().
  const stop = () => {
    controller.current?.abort();
    request.current += 1;
    setPending(false);
  };

  const regenerate = () => {
    if (!active) return;
    const lastUser = lastIndex(active.messages, (m) => m.role === "user");
    const m = active.messages[lastUser];
    if (m?.role === "user") {
      changeDraft(m.text);
      setRetryAt(lastUser);
    }
  };

  if (status.isPending) return <Skeleton rows={4} />;
  if (status.isError) return <ErrorState error={status.error} retry={() => status.refetch()} />;
  if (!enabled) return <Empty>{t(status.data.egress_enabled ? "Copilot is not configured on this server." : EGRESS_OFF)}</Empty>;

  return (
    <div className={compact ? "relative flex h-full overflow-hidden" : "-m-4 flex h-[calc(var(--page-h,calc(100dvh-4.5rem))+2rem)] overflow-hidden"}>
      {sidebar && (
        <aside aria-label={t("Chats")} className={`panel-enter ${compact ? "absolute inset-0 z-10 flex flex-col bg-panel" : "hidden w-64 shrink-0 flex-col border-r border-line/60 bg-panel md:flex"}`}>
          <div className="flex items-center gap-1 p-2">
            <IconButton label={t("Hide sidebar")} onClick={() => setSidebar(false)}>
              <PanelLeft size={18} />
            </IconButton>
            <button
              className="ml-auto inline-flex h-9 cursor-pointer items-center gap-2 rounded-md px-3 text-[13px] transition-colors hover:bg-raised"
              onClick={() => {
                selectChat(null);
                if (compact) setSidebar(false);
              }}
            >
              <SquarePen size={16} aria-hidden /> {t("New chat")}
            </button>
          </div>
          <Link to={`/projects/${projectId}`} className="mx-2 mb-2 flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-muted hover:bg-raised hover:text-fg">
            <ArrowLeft size={14} aria-hidden /> <span className="truncate">{project?.name ?? t("Project {id}", { id: projectId })}</span>
          </Link>
          <p className="px-5 pb-1 text-xs font-medium text-muted">{t("Recent")}</p>
          <nav className="flex-1 space-y-0.5 overflow-y-auto px-2 pb-2">
            {chats.length === 0 && <p className="px-3 py-2 text-xs text-muted">{t("No chats yet.")}</p>}
            {chats.map((c) => (
              <div key={c.id} className={`group flex items-center rounded-md transition-colors ${c.id === activeId ? "bg-raised" : "hover:bg-raised"}`}>
                <button className="flex-1 cursor-pointer truncate rounded-md px-3 py-1.5 text-left text-[13px] leading-6" title={c.title} onClick={() => {
                  selectChat(c.id);
                  if (compact) setSidebar(false);
                }}>
                  {c.title || t("New chat")}
                </button>
                <button
                  aria-label={t("Delete chat")}
                  className="mr-1 cursor-pointer rounded-md p-1 text-muted opacity-0 transition hover:text-sev-critical group-focus-within:opacity-100 group-hover:opacity-100 pointer-coarse:opacity-100"
                  onClick={() => {
                    update((prev) => prev.filter((x) => x.id !== c.id));
                    if (c.id === activeId) selectChat(null);
                  }}
                >
                  <Trash2 size={14} aria-hidden />
                </button>
              </div>
            ))}
          </nav>
        </aside>
      )}
      <section className="flex min-w-0 flex-1 flex-col bg-bg">
        <header className="shrink-0 space-y-1 px-3 py-2">
          {!compact && <Breadcrumb items={[{ label: t("Projects"), to: "/" },
            { label: project?.name ?? t("Project {id}", { id: projectId }), to: `/projects/${projectId}` }]} />}
          <div className="flex items-center gap-2">
            {compact ? <span className="truncate text-sm font-semibold">Axiom Copilot</span>
              : <h1 className="truncate text-[24px] leading-tight font-semibold tracking-tight">Axiom Copilot</h1>}
            <span className="truncate text-xs text-muted">{status.data.model}</span>
            {!sidebar && (
              <div className="ml-auto flex gap-1">
                <IconButton label={t("Show sidebar")} onClick={() => setSidebar(true)}><PanelLeft size={18} /></IconButton>
                <IconButton label={t("New chat")} onClick={() => selectChat(null)}><SquarePen size={18} /></IconButton>
              </div>
            )}
          </div>
        </header>
        {active ? (
          <Thread messages={active.messages} pending={pending} onRegenerate={regenerate} />
        ) : (
          <Welcome name={project?.name} onPick={changeDraft} disabled={pending} compact={compact} />
        )}
        <Composer text={draft} onChange={changeDraft} onSend={send} onStop={stop} busy={pending}
          consent={consent} onConsent={(checked) => setConsentedModel(checked ? status.data.model : null)} model={status.data.model} />
      </section>
    </div>
  );
}

function Welcome({ name, onPick, disabled, compact }: { name?: string; onPick: (q: string) => void; disabled: boolean; compact: boolean }) {
  const { t } = useT();
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-8 overflow-y-auto px-4">
      <div className="text-center">
        <Sparkles size={32} className="mx-auto mb-3 text-accent" aria-hidden />
        <h2 className={compact ? "text-lg font-semibold" : "text-2xl font-semibold"}>{t("What would you like to know?")}</h2>
        {name && <p className="mt-1 text-sm text-muted">{name}</p>}
      </div>
      <div className={`grid w-full max-w-3xl gap-3 ${compact ? "" : "sm:grid-cols-2"}`}>
        {SUGGESTED.map((en) => (
          <button
            key={en}
            disabled={disabled}
            onClick={() => onPick(t(en))}
            className="flex cursor-pointer items-start gap-2 rounded-2xl border border-line bg-panel p-4 text-left text-sm hover:bg-raised disabled:opacity-50"
          >
            <MessageSquare size={16} className="mt-0.5 shrink-0 text-muted" aria-hidden />
            {t(en)}
          </button>
        ))}
      </div>
    </div>
  );
}

function Thread({ messages, pending, onRegenerate }: { messages: Msg[]; pending: boolean; onRegenerate: () => void }) {
  const end = useRef<HTMLDivElement>(null);
  const { t } = useT();
  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, pending]);
  const lastAnswer = lastIndex(messages, (m) => m.role !== "user");
  return (
    <div className="flex-1 overflow-y-auto" aria-live="polite">
      <div className="mx-auto max-w-3xl space-y-6 px-4 py-6">
        {messages.map((m, i) =>
          m.role === "user" ? (
            <div key={i} className="flex justify-end">
              <p className="max-w-[80%] whitespace-pre-wrap rounded-3xl bg-raised px-5 py-2.5 text-[15px] leading-7">{m.text}</p>
            </div>
          ) : (
            <Assistant key={i}>
              {m.role === "assistant" ? (
                <>
                  <Answer a={m.answer} />
                  <Actions a={m.answer} onRegenerate={i === lastAnswer && !pending ? onRegenerate : undefined} />
                </>
              ) : (
                <div role="alert" className="text-sm text-sev-critical">
                  {m.text}
                  {i === lastAnswer && !pending && (
                    <button className="ml-2 cursor-pointer underline" onClick={onRegenerate}>
                      {t("Try again")}
                    </button>
                  )}
                </div>
              )}
            </Assistant>
          ),
        )}
        {pending && (
          <Assistant>
            <span className="flex h-7 items-center gap-1" aria-label={t("Thinking…")}>
              {[0, 150, 300].map((d) => (
                <span key={d} className="size-2 animate-bounce rounded-full bg-muted" style={{ animationDelay: `${d}ms` }} />
              ))}
            </span>
          </Assistant>
        )}
        <div ref={end} />
      </div>
    </div>
  );
}

const Assistant = ({ children }: { children: React.ReactNode }) => (
  <div className="flex gap-4">
    <span className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full border border-line bg-panel">
      <Sparkles size={16} className="text-accent" aria-hidden />
    </span>
    <div className="min-w-0 flex-1">{children}</div>
  </div>
);

function Actions({ a, onRegenerate }: { a: CopilotAnswer; onRegenerate?: () => void }) {
  const { t } = useT();
  const [copied, setCopied] = useState(false);
  const copy = () =>
    navigator.clipboard?.writeText(plainText(a)).then(
      () => (setCopied(true), setTimeout(() => setCopied(false), 1500)),
      () => setCopied(false),
    );
  return (
    <div className="mt-2 flex gap-1 text-muted">
      <IconButton label={copied ? t("Copied") : t("Copy")} onClick={copy}>
        {copied ? <Check size={16} /> : <Copy size={16} />}
      </IconButton>
      {onRegenerate && (
        <IconButton label={t("Regenerate")} onClick={onRegenerate}>
          <RotateCcw size={16} />
        </IconButton>
      )}
    </div>
  );
}

function Composer({ text, onChange, onSend, onStop, busy, consent, onConsent, model }: {
  text: string; onChange: (text: string) => void; onSend: () => void; onStop: () => void; busy: boolean;
  consent: boolean; onConsent: (checked: boolean) => void; model: string;
}) {
  const { t } = useT();
  const id = useId(); // the dock and the page can both hold a composer
  return (
    <form
      className="mx-auto w-full max-w-3xl space-y-2 px-4 pb-3"
      onSubmit={(e) => {
        e.preventDefault();
        onSend();
      }}
    >
      <div data-composer className="flex items-end gap-2 rounded-3xl border border-line bg-panel p-2 pl-5 shadow-sm focus-within:border-accent">
        <label htmlFor={id} className="sr-only">
          {t("Message Copilot")}
        </label>
        <textarea
          id={id}
          rows={1}
          maxLength={2000}
          value={text}
          placeholder={t("Ask about revisions, findings, health index or quantities")}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              onSend();
            }
          }}
          className="field-sizing-content max-h-48 min-h-6 flex-1 resize-none bg-transparent py-1.5 text-[15px] outline-none placeholder:text-muted"
        />
        {busy ? (
          <button type="button" aria-label={t("Stop")} onClick={onStop} className="flex size-9 shrink-0 cursor-pointer items-center justify-center rounded-full bg-fg text-bg">
            <Square size={14} fill="currentColor" aria-hidden />
          </button>
        ) : (
          <button
            aria-label={t("Send")}
            disabled={!text.trim() || !consent}
            className="flex size-9 shrink-0 cursor-pointer items-center justify-center rounded-full bg-fg text-bg disabled:cursor-not-allowed disabled:opacity-30"
          >
            <ArrowUp size={18} aria-hidden />
          </button>
        )}
      </div>
      <label className="flex items-start gap-2 px-2 text-xs text-muted">
        <input type="checkbox" checked={consent} disabled={busy || !text.trim()} onChange={(e) => onConsent(e.target.checked)} />
        {t("Allow Copilot to send this question, recent chat history and relevant project data to {model}.", { model })}
      </label>
    </form>
  );
}

const IconButton = ({ label, onClick, children }: { label: string; onClick: () => void; children: React.ReactNode }) => (
  <button type="button" aria-label={label} title={label} onClick={onClick} className="cursor-pointer rounded-lg p-1.5 hover:bg-raised hover:text-fg">
    {children}
  </button>
);
