import type { UseQueryResult } from "@tanstack/react-query";
import {
  CircleAlert,
  CircleDashed,
  CircleX,
  Info,
  OctagonAlert,
  RotateCw,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";
import { Link, Outlet, useLocation } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";
import { auth, type ApiError } from "./api/client";
import { useModels, useRevision } from "./api/queries";
import { LANGS, locale, tokenLabel, useT } from "./i18n";
import { codeText, errorCode } from "./errors";
import { STATUS } from "./status";
import { SignIn } from "./pages/SignIn";
import { clearCache } from "./viewer/cache";

export const SEVERITIES = ["critical", "high", "medium", "low", "info"] as const;

const SEV_ICON: Record<string, LucideIcon> = {
  critical: OctagonAlert,
  high: TriangleAlert,
  medium: CircleAlert,
  low: Info,
  info: Info,
};
const SEV_TEXT: Record<string, string> = {
  critical: "text-sev-critical",
  high: "text-sev-high",
  medium: "text-sev-medium",
  low: "text-sev-low",
  info: "text-sev-info",
};


export function Severity({ value }: { value: string }) {
  const { t } = useT();
  const Icon = SEV_ICON[value] ?? Info;
  return (
    <span className={`inline-flex items-center gap-1 ${SEV_TEXT[value] ?? ""}`}>
      <Icon size={14} aria-hidden />
      {t(value)}
    </span>
  );
}

/** Why a control is missing or disabled for this role. */
export function RoleNote() {
  const { t } = useT();
  return <p className="text-xs text-muted" data-testid="role-note">{t("Your role in this project does not allow this.")}</p>;
}

/** Generated concept model: never a deliverable (P19/R7, L16). */
export function ConceptBadge() {
  const { t } = useT();
  return (
    <span className="rounded border border-sev-high px-1.5 py-0.5 text-xs font-medium text-sev-high" title={t("Concept only — not for construction. It cannot be frozen as a result record.")}>
      {t("Concept only")}
    </span>
  );
}

export function Status({ value }: { value: string }) {
  const { t } = useT();
  const [Icon, cls] = STATUS[value] ?? [CircleDashed, "text-muted"];
  return (
    <span className={`inline-flex items-center gap-1 ${cls}`}>
      <Icon size={14} aria-hidden />
      {tokenLabel(t, value)}
    </span>
  );
}

/** Resolved token colour (hex) for canvas/WebGL consumers that cannot read CSS variables. */
export const tokenColor = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(`--color-${name}`).trim();

export const fmt = (n: number | null | undefined, digits = 1) =>
  n == null ? "—" : n.toLocaleString(locale(), { minimumFractionDigits: digits, maximumFractionDigits: digits });
export const fmtDate = (iso: string) => new Date(iso).toLocaleDateString(locale());
export const date = (iso: string) => iso.replace("T", " ").slice(0, 16);
export const bytes = (n: number) => (n < 1e6 ? `${(n / 1e3).toFixed(1)} kB` : `${(n / 1e6).toFixed(1)} MB`);

export function Panel({ title, actions, children }: { title?: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-md border border-line/60 bg-panel">
      {title && (
        <header className="flex flex-wrap items-center justify-between gap-2 px-4 pt-3">
          <h2 className="text-xs font-medium text-muted">{title}</h2>
          {actions}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

export const btn =
  "inline-flex h-[28px] items-center gap-1.5 rounded-md px-2.5 text-[13px] transition-colors hover:bg-raised disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer";
export const btnPrimary =
  "inline-flex h-[28px] items-center gap-1.5 rounded-md bg-accent px-3 text-[13px] font-medium text-accent-fg underline-offset-2 hover:underline disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer";
export const input = "h-8 rounded border border-muted/70 bg-bg px-2 text-sm placeholder:text-muted";

export function Skeleton({ rows = 3 }: { rows?: number }) {
  const { t } = useT();
  return (
    <div aria-busy="true" aria-label={t("Loading")} className="space-y-2">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="h-4 animate-pulse rounded bg-raised" />
      ))}
    </div>
  );
}

// a copilot 403 is the server refusing model egress or a missing consent, not a role problem
const roleDenied = (e: Error) => (e as ApiError).status === 403 && (e as ApiError).code !== "copilot_forbidden";

export function ErrorState({ error, retry }: { error: Error; retry?: () => void }) {
  const { t } = useT();
  return (
    <div role="alert" className="flex items-start gap-2 text-sm">
      <CircleX size={16} className="mt-0.5 shrink-0 text-sev-critical" aria-hidden />
      <div className="space-y-2">
        <p>{roleDenied(error) ? t("Your role in this project does not allow this.") : (codeText(t, errorCode(error)) ?? error.message)}</p>
        {!roleDenied(error) && codeText(t, errorCode(error)) && (
          <details className="text-xs text-muted">
            <summary>{t("Details")}</summary>
            <code>{errorCode(error)}: {error.message}</code>
          </details>
        )}
        {retry && (
          <button className={btn} onClick={retry}>
            <RotateCw size={14} aria-hidden /> {t("Retry")}
          </button>
        )}
      </div>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-4 text-center text-sm text-muted">{children}</p>;
}

/** Loading / error / empty handling shared by every query. */
export function Q<T>({
  q,
  empty,
  rows,
  children,
}: {
  q: UseQueryResult<T>;
  empty?: (d: T) => ReactNode | false;
  rows?: number;
  children: (d: T) => ReactNode;
}) {
  if (q.isPending) return <Skeleton rows={rows} />;
  if (q.isError) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  const e = empty?.(q.data);
  return e ? <Empty>{e}</Empty> : <>{children(q.data)}</>;
}

export function Shell() {
  const { t, lang, setLang } = useT();
  const token = useSyncExternalStore(auth.subscribe, auth.token);
  const signInNeeded = useSyncExternalStore(auth.subscribe, auth.signInNeeded);
  const expired = useSyncExternalStore(auth.subscribe, auth.expired);
  const publicPage = useLocation().pathname.startsWith("/invite/"); // invite links work before signing in
  const epoch = useSyncExternalStore(auth.subscribe, auth.epoch);
  const gated = signInNeeded && !publicPage;
  const qc = useQueryClient();
  const signOut = () => {
    const revoke = auth.signOut(); // forgets the token synchronously (clearing the departing account's tabs), then revokes it
    void qc.cancelQueries();
    qc.clear(); // the back button must not show the previous account's cached data
    clearCache();
    return revoke;
  };
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:p-2">
        {t("Skip to content")}
      </a>
      <header className="flex min-h-11 items-center gap-5 bg-ink px-4 text-ink-fg">
        <Link to="/" className="flex items-center gap-2 text-[15px] font-medium tracking-tight" aria-label="Axiom Labs">
          <svg viewBox="0 0 64 64" className="size-5" aria-hidden="true">
            <path d="M26 8 L38 2 L60 54 L48 60 Z" fill="var(--color-hv)" />
            <path d="M4 60 L26 8 L48 60 Z M17 60 L26 39 L35 60 Z" fill="currentColor" fillRule="evenodd" />
          </svg>
          axiom <span className="text-[13px] font-normal text-ink-muted">Labs</span>
        </Link>
        <nav className="text-sm text-ink-muted">
          <Link to="/" className="hover:text-ink-fg">
            {t("Projects")}
          </Link>
        </nav>
        {token && (
          <div className="ml-auto flex items-center gap-3 text-xs text-ink-muted">
            <Link to="/account" className="hover:text-ink-fg">
              {t("Account")}
            </Link>
            <button className="cursor-pointer hover:text-ink-fg" onClick={signOut}>
              {t("Sign out")}
            </button>
          </div>
        )}
        <div role="group" aria-label={t("Language")} className={`${token ? "" : "ml-auto "}flex text-xs`}>
          {LANGS.map((l) => (
            <button
              key={l}
              aria-pressed={lang === l}
              onClick={() => setLang(l)}
              className={`cursor-pointer px-2 py-1 uppercase ${lang === l ? "font-semibold text-ink-fg" : "text-ink-muted hover:text-ink-fg"}`}
            >
              {l}
            </button>
          ))}
        </div>
        {lang === "kk" && <span className="max-w-xs text-[11px] leading-tight text-ink-muted" data-testid="kk-draft-notice">{t("Kazakh text is machine-drafted and awaits review by a native speaker.")}</span>}
      </header>
      <aside>
        <p role="note" data-testid="result-banner" className="border-b border-line bg-raised px-4 py-1.5 text-xs text-muted">
        {t("Result of an automated check of the information in the model. It is not an expert conclusion, an acceptance decision or confirmation of building safety. KZ norm clauses are a draft not verified by a KZ specialist; some results rest on data declared by the designer.")}
      </p>
      </aside>
      <main id="main" className="flex-1 p-4">
        {gated && <SignIn />}
        {/* An expired session keeps the page mounted (hidden), so unsent form input survives the re-sign-in. */}
        {(!gated || expired) && <div key={epoch} hidden={gated} inert={gated}><Outlet /></div>}
      </main>
    </div>
  );
}

type Crumb = { label: string; to?: string };

export function Breadcrumb({ items }: { items: Crumb[] }) {
  const { t } = useT();
  return (
    <nav aria-label={t("Breadcrumb")} className="min-w-0 text-[13px] leading-5 text-muted">
      <ol className="flex items-center gap-1.5">
        {items.map(({ label, to }, i) => (
          <li key={i} className="flex min-w-0 items-center gap-1.5">
            {i > 0 && <span aria-hidden>/</span>}
            {to ? <Link to={to} title={label} className="truncate rounded-md transition-colors hover:bg-raised hover:text-fg">{label}</Link>
              : <span title={label} className="truncate">{label}</span>}
          </li>
        ))}
      </ol>
    </nav>
  );
}

export function PageHeader({ title, items, badge, actions }: { title: string; items: Crumb[]; badge?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="min-w-0 space-y-1.5">
      <Breadcrumb items={items} />
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h1 className="min-w-0 break-words text-[24px] leading-tight font-semibold tracking-tight">{title}</h1>
        {badge}
        {actions && <div className="ml-auto flex min-w-0 flex-wrap items-center justify-end gap-2">{actions}</div>}
      </div>
    </header>
  );
}

export function RevisionCodes(
  { suitability, revision_code }: { suitability?: string | null; revision_code?: string | null },
) {
  const { t } = useT();
  if (!suitability && !revision_code) return null;
  return (
    <span className="flex flex-wrap gap-x-3 text-xs text-muted break-all">
      {suitability && <span>{t("Suitability code")} <b className="text-fg">{suitability}</b></span>}
      {revision_code && <span>{t("Revision code")} <b className="text-fg">{revision_code}</b></span>}
    </span>
  );
}

export function RevisionNav({ revisionId, title, actions }: { revisionId: number; title: string; actions?: ReactNode }) {
  const { t } = useT();
  const r = useRevision(revisionId).data;
  const concept = useModels(r?.project_id ?? 0, r != null).data?.find((m) => m.id === r?.model_id)?.concept;
  const items = r ? [
    { label: r.project_name, to: `/projects/${r.project_id}` },
    { label: r.model_name, to: `/projects/${r.project_id}?model=${r.model_id}` },
    { label: `r${r.seq}` },
  ] : [{ label: t("Projects"), to: "/" }];
  return (
    <div className="space-y-1">
      <PageHeader title={title} items={items} badge={concept && <ConceptBadge />} actions={actions} />
      {r && <RevisionCodes suitability={r.suitability} revision_code={r.revision_code} />}
    </div>
  );
}
