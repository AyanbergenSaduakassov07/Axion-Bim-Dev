import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Folder, Plus } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { postJson, type Project } from "../api/client";
import { useProjects } from "../api/queries";
import { useT } from "../i18n";
import { btnPrimary, date, ErrorState, input, Panel, Q, row, table, thead } from "../ui";
import { roleLabel } from "./team";

/** Create-by-name form shared by projects and models. */
export function NameForm({
  label,
  placeholder,
  submit: submitLabel,
  path,
  invalidate,
  onCreated,
}: {
  label: string;
  placeholder: string;
  submit: string;
  path: string;
  invalidate: unknown[];
  onCreated?: (id: number) => void;
}) {
  const [name, setName] = useState("");
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: (n: string) => postJson<{ id: number }>(path, { name: n }),
    onSuccess: (created) => {
      setName("");
      qc.invalidateQueries({ queryKey: invalidate });
      onCreated?.(created.id);
    },
  });
  const submit = (e: { preventDefault(): void }) => {
    e.preventDefault();
    if (name.trim()) m.mutate(name.trim());
  };
  return (
    <form onSubmit={submit} className="space-y-2">
      <div className="flex gap-2">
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
        <button className={btnPrimary} disabled={!name.trim() || m.isPending}>
          <Plus size={14} aria-hidden /> {submitLabel}
        </button>
      </div>
      {m.isError && <ErrorState error={m.error} />}
    </form>
  );
}

export function Projects() {
  const q = useProjects();
  const navigate = useNavigate();
  const { t } = useT();
  return (
    <div className="space-y-4">
      <div className="-mx-4 -mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line bg-panel px-4 py-2.5">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-muted">axiom · {t("Project Browser")}</p>
          <h1 className="text-base font-semibold">{t("Projects")}</h1>
        </div>
        <div className="ml-auto">
          <NameForm label={t("Project name")} placeholder={t("New project name")} submit={t("Create project")} path="/projects" invalidate={["projects"]} onCreated={(id) => navigate(`/projects/${id}`)} />
        </div>
      </div>
      <div className="mx-auto max-w-5xl">
        <Panel title={t("All projects")}>
          <Q q={q} empty={(d) => d.length === 0 && t("No projects yet. Create one above.")}>
            {(projects: Project[]) => (
              <div className="-m-3 overflow-x-auto">
                <table className={table}>
                  <thead className={thead}>
                    <tr>
                      <th className="w-20 px-3 py-1.5 font-medium">ID</th>
                      <th className="px-3 py-1.5 font-medium">{t("Name")}</th>
                      <th className="px-3 py-1.5 font-medium">{t("Role")}</th>
                      <th className="px-3 py-1.5 text-right font-medium">{t("Created")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {projects.map((p) => (
                      <tr key={p.id} className={row}>
                        <td className="px-3 py-2 font-mono text-xs text-muted">P-{String(p.id).padStart(3, "0")}</td>
                        <td className="px-3 py-2">
                          <Link className="inline-flex items-center gap-2 font-medium text-accent hover:underline" to={`/projects/${p.id}`}>
                            <Folder size={14} aria-hidden className="text-muted" />
                            {p.name}
                          </Link>
                        </td>
                        <td className="px-3 py-2 text-muted">{roleLabel(p.role, t)}</td>
                        <td className="px-3 py-2 text-right font-mono text-xs text-muted">{date(p.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Q>
        </Panel>
      </div>
    </div>
  );
}
