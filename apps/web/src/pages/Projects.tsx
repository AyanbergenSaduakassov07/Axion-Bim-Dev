import { useMutation, useQueries, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Plus } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { postJson, type Dashboard, type Project, type SectionCode } from "../api/client";
import { dashboardQuery, useProjects } from "../api/queries";
import { useT } from "../i18n";
import { btn, date, ErrorState, fmt, input, PageHeader, Q } from "../ui";
import { SectionSelect } from "./SectionSettings";

/** Create-by-name form shared by projects and models. */
export function NameForm({
  label,
  placeholder,
  submit: submitLabel,
  path,
  invalidate,
  sectionCodes,
  onCreated,
}: {
  label: string;
  placeholder: string;
  submit: string;
  path: string;
  invalidate: unknown[][];
  sectionCodes?: SectionCode[];
  onCreated?: (id: number) => void;
}) {
  const [name, setName] = useState("");
  const [section, setSection] = useState<SectionCode | null>(null);
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: (n: string) => postJson<{ id: number }>(path, sectionCodes ? { name: n, section } : { name: n }),
    onSuccess: (created) => {
      setName("");
      setSection(null);
      for (const queryKey of invalidate) void qc.invalidateQueries({ queryKey });
      onCreated?.(created.id);
    },
  });
  const submit = (e: { preventDefault(): void }) => {
    e.preventDefault();
    if (name.trim()) m.mutate(name.trim());
  };
  return (
    <form onSubmit={submit} className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <label className="sr-only" htmlFor={`new-${path}`}>
          {label}
        </label>
        <input
          id={`new-${path}`}
          className={`${input} w-64`}
          placeholder={placeholder}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        {sectionCodes && <SectionSelect codes={sectionCodes} value={section} onChange={setSection} disabled={m.isPending} />}
        <button className={btn} disabled={!name.trim() || m.isPending}>
          <Plus size={14} aria-hidden /> {submitLabel}
        </button>
      </div>
      {m.isError && <ErrorState error={m.error} />}
    </form>
  );
}

type Card = { project: Project; d?: Dashboard };

/** Latest audited MHI per model, averaged across the project. */
function health(d: Dashboard): number | undefined {
  const last = d.models.map((m) => m.trend.filter((p) => p.score != null).at(-1)?.score).filter((v): v is number => v != null);
  return last.length ? last.reduce((a, b) => a + b, 0) / last.length : undefined;
}
// lead with delivery decisions; the raw finding count stays on the project dashboard (pilot P4)
const decided = (d: Dashboard, ...ds: string[]) => d.models.filter((m) => m.decision && ds.includes(m.decision)).length;
const accepted = (d: Dashboard) => decided(d, "accepted", "accepted_with_comments");
const rejected = (d: Dashboard) => decided(d, "rejected");
const audited = (d: Dashboard) => d.models.filter((m) => m.decision).length;

export function Projects() {
  const q = useProjects();
  const navigate = useNavigate();
  const { t } = useT();
  const dashboards = useQueries({ queries: (q.data ?? []).map((p) => dashboardQuery(p.id)) });
  const cards: Card[] = (q.data ?? []).map((project, i) => ({ project, d: dashboards[i]?.data }));
  const loaded = cards.flatMap((c) => (c.d ? [c.d] : []));
  // totals only once every dashboard is in, so a partial sum never reads as the real figure
  const sum = (f: (d: Dashboard) => number) => (loaded.length === cards.length ? loaded.reduce((a, d) => a + f(d), 0) : undefined);
  return (
    <div className="mx-auto max-w-6xl space-y-6 py-2">
      <PageHeader title={t("Projects")} items={[{ label: "Axiom Labs" }, { label: t("Portfolio") }]}
        actions={<NameForm label={t("Project name")} placeholder={t("New project name")} submit={t("Create project")} path="/projects" invalidate={[["projects"]]} onCreated={(id) => navigate(`/projects/${id}`)} />} />
      {cards.length > 0 && (
        <dl className="grid grid-cols-2 overflow-hidden rounded-md border border-line bg-panel md:grid-cols-4">
          <Figure label={t("Projects")} value={fmt(cards.length, 0)} />
          <Figure label={t("Models")} value={fmt(sum((d) => d.models.length), 0)} />
          <Figure label={t("Deliveries without blocking findings")} value={`${fmt(sum(accepted), 0)} / ${fmt(sum(audited), 0)}`} />
          <Figure label={t("Deliveries with blocking findings")} value={fmt(sum(rejected), 0)} alert={(sum(rejected) ?? 0) > 0} />
        </dl>
      )}
      <Q q={q} empty={(d) => d.length === 0 && <Quickstart />}>
        {() => (
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" aria-label={t("All projects")}>
            {cards.map((c) => (
              <ProjectCard key={c.project.id} c={c} />
            ))}
          </ul>
        )}
      </Q>
    </div>
  );
}

function Figure({ label, value, alert }: { label: string; value: string; alert?: boolean }) {
  return (
    <div className="border-line px-4 py-3 not-last:border-r max-md:nth-2:border-r-0 max-md:nth-[-n+2]:border-b">
      <dt className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">{label}</dt>
      <dd className={`mt-1 text-3xl font-light tracking-tight tabular-nums ${alert ? "text-sev-critical" : ""}`}>{value}</dd>
    </div>
  );
}

function ProjectCard({ c: { project: p, d } }: { c: Card }) {
  const { t } = useT();
  const mhi = d && health(d);
  return (
    <li className="group relative flex flex-col rounded-md border border-line bg-panel transition-colors hover:border-accent">
      <div className="h-1 rounded-t-md bg-ink transition-colors group-hover:bg-hv" aria-hidden />
      <div className="flex flex-1 flex-col gap-4 p-4">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">
            P-{String(p.id).padStart(3, "0")} · {date(p.created_at)}
          </p>
          <h2 className="mt-1 text-lg leading-snug font-medium">
            <Link className="after:absolute after:inset-0 after:rounded-md focus-visible:outline-none! focus-visible:after:outline-2 focus-visible:after:outline-offset-2 focus-visible:after:outline-accent" to={`/projects/${p.id}`}>
              {p.name}
            </Link>
          </h2>
        </div>
        <dl className="mt-auto grid grid-cols-3 gap-2 border-t border-line pt-3 text-sm">
          <Mini label={t("Models")} value={d ? fmt(d.models.length, 0) : "—"} />
          <Mini label={t("Health index")} value={fmt(mhi)} />
          <Mini label={t("No blocking findings")} value={d ? `${accepted(d)} / ${audited(d)}` : "—"} alert={!!d && rejected(d) > 0} />
        </dl>
      </div>
      <ArrowUpRight size={16} aria-hidden className="absolute top-4 right-4 text-muted transition-colors group-hover:text-accent" />
    </li>
  );
}

function Mini({ label, value, alert }: { label: string; value: string; alert?: boolean }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className={`text-xl font-light tabular-nums ${alert ? "text-sev-critical" : ""}`}>{value}</dd>
    </div>
  );
}

/** First-run empty state: three steps from nothing to a first result. */
function Quickstart() {
  const { t } = useT();
  return (
    <span className="mx-auto block max-w-md space-y-1 text-left" data-testid="quickstart">
      <strong className="block text-sm font-medium text-fg">{t("How to start")}</strong>
      <span className="block">{t("1. Create a project above.")}</span>
      <span className="block">{t("2. Open it and add a model (a file in IFC format).")}</span>
      <span className="block">{t("3. Upload the file and open the result: the findings and what was not checked.")}</span>
    </span>
  );
}
