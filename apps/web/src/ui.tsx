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
import { Link, NavLink, Outlet } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { useState, useSyncExternalStore, type FormEvent } from "react";
import { auth, type ApiError } from "./api/client";
import { useModels, useRevision } from "./api/queries";
import { LANGS, locale, tokenLabel, useT } from "./i18n";
import { STATUS } from "./status";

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

/** Generated concept model: never a deliverable (P19/R7, L16). */
export function ConceptBadge() {
  const { t } = useT();
  return (
    <span className="rounded border border-sev-high px-1.5 py-0.5 text-xs font-medium text-sev-high" title={t("Concept only — not for construction. It cannot receive a delivery certificate.")}>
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
    <section className="rounded border border-line bg-panel">
      {title && (
        <header className="flex items-center justify-between border-b border-line px-3 py-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-muted">{title}</h2>
          {actions}
        </header>
      )}
      <div className="p-3">{children}</div>
    </section>
  );
}

export const btn =
  "inline-flex h-8 items-center gap-1.5 rounded border border-line bg-raised px-3 text-sm hover:border-accent disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer";
export const btnPrimary =
  "inline-flex h-8 items-center gap-1.5 rounded bg-accent px-3 text-sm font-medium text-accent-fg hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer";
export const input = "h-8 rounded border border-line bg-bg px-2 text-sm placeholder:text-muted";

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

export function ErrorState({ error, retry }: { error: Error; retry?: () => void }) {
  const { t } = useT();
  return (
    <div role="alert" className="flex items-start gap-2 text-sm">
      <CircleX size={16} className="mt-0.5 shrink-0 text-sev-critical" aria-hidden />
      <div className="space-y-2">
        <p>{(error as ApiError).status === 403 ? t("Your role in this project does not allow this.") : error.message}</p>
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

/** Shown when the API answers 401: the server runs with AXIOM_AUTH on and this tab has no valid token. */
function SignIn() {
  const { t } = useT();
  const qc = useQueryClient();
  const [value, setValue] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    auth.setToken(value);
    qc.invalidateQueries();
  };
  return (
    <form onSubmit={submit} className="mx-auto mt-16 max-w-md space-y-3 text-sm">
      <h1 className="text-base font-semibold">{t("Sign in")}</h1>
      <p className="text-muted">{t("This server requires an access token. Ask the project owner to run `axiom user token NAME` for you.")}</p>
      <label className="block space-y-1">
        <span>{t("Access token")}</span>
        <input className={`${input} w-full`} type="password" autoComplete="off" value={value} onChange={(e) => setValue(e.target.value)} placeholder="axm_…" required />
      </label>
      {auth.token() && <p className="text-sev-high">{t("The token was not accepted. Check it and try again.")}</p>}
      <button className={btnPrimary} type="submit">
        {t("Sign in")}
      </button>
    </form>
  );
}

export function Shell() {
  const { t, lang, setLang } = useT();
  const token = useSyncExternalStore(auth.subscribe, auth.token);
  const signInNeeded = useSyncExternalStore(auth.subscribe, auth.signInNeeded);
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:p-2">
        {t("Skip to content")}
      </a>
      <header className="flex h-10 items-center gap-4 border-b border-line bg-panel px-4">
        <Link to="/" className="text-sm font-semibold tracking-wide">
          AXIOM <span className="text-muted">BIM</span>
        </Link>
        <nav className="text-sm text-muted">
          <Link to="/" className="hover:text-fg">
            {t("Projects")}
          </Link>
        </nav>
        {token && (
          <button className="ml-auto cursor-pointer text-xs text-muted hover:text-fg" onClick={() => auth.setToken(null)}>
            {t("Sign out")}
          </button>
        )}
        <div role="group" aria-label={t("Language")} className={`${token ? "" : "ml-auto "}flex text-xs`}>
          {LANGS.map((l) => (
            <button
              key={l}
              aria-pressed={lang === l}
              onClick={() => setLang(l)}
              className={`cursor-pointer px-2 py-1 uppercase ${lang === l ? "font-semibold text-fg" : "text-muted hover:text-fg"}`}
            >
              {l}
            </button>
          ))}
        </div>
      </header>
      <main id="main" className="flex-1 p-4">
        {signInNeeded ? <SignIn /> : <Outlet />}
      </main>
    </div>
  );
}

/** Breadcrumb (project / model / revision) and tabs shared by every revision page, so none is a dead end. */
export function RevisionNav({ revisionId, title, actions }: { revisionId: number; title: string; actions?: ReactNode }) {
  const { t } = useT();
  const r = useRevision(revisionId).data;
  const concept = useModels(r?.project_id ?? 0, r != null).data?.find((m) => m.id === r?.model_id)?.concept;
  const tab = ({ isActive }: { isActive: boolean }) =>
    `border-b-2 px-2 py-1 ${isActive ? "border-accent text-fg" : "border-transparent text-muted hover:text-fg"}`;
  return (
    <div className="space-y-2">
      <nav aria-label={t("Breadcrumb")} className="text-xs text-muted">
        {r ? (
          <>
            <Link className="hover:text-fg" to={`/projects/${r.project_id}`}>
              {r.project_name}
            </Link>
            {" / "}
            <Link className="hover:text-fg" to={`/projects/${r.project_id}?model=${r.model_id}`}>
              {r.model_name}
            </Link>
            {` / r${r.seq}`}
          </>
        ) : (
          "\u00a0"
        )}
      </nav>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold">{title}</h1>
        {concept && <ConceptBadge />}
        <nav className="flex text-sm">
          <NavLink className={tab} to={`/revisions/${revisionId}/quality`}>
            {t("Quality")}
          </NavLink>
          <NavLink className={tab} to={`/revisions/${revisionId}/explorer`}>
            {t("3D model")}
          </NavLink>
          <NavLink className={tab} to={`/revisions/${revisionId}/quantities`}>
            {t("Quantities")}
          </NavLink>
          <NavLink className={tab} to={`/revisions/${revisionId}/query`}>
            {t("Query")}
          </NavLink>
          {r && (
            <NavLink className={tab} to={`/models/${r.model_id}/revisions`}>
              {t("Revisions")}
            </NavLink>
          )}
        </nav>
        <div className="ml-auto flex items-center gap-2">{actions}</div>
      </div>
    </div>
  );
}
