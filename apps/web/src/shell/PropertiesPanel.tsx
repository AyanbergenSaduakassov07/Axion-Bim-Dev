import type { ReactNode } from "react";
import { useRevision } from "../api/queries";
import { useT } from "../i18n";
import { bytes, fmt } from "../ui";
import { useActiveViewer } from "./activeViewer";
import { Inspector } from "./Inspector";

/** Right panel: the selected element's inspector, or the open revision's properties when nothing is selected. */
export function PropertiesPanel({ revisionId }: { revisionId?: number }) {
  const { t } = useT();
  const { selected } = useActiveViewer();
  const r = useRevision(revisionId).data;
  if (!r) return <p className="text-muted">{t("Open a revision to see its properties.")}</p>;
  if (selected) return <Inspector key={selected} revisionId={r.id} projectId={r.project_id} globalId={selected} />;
  const top = Object.entries(r.class_counts).sort((a, b) => b[1] - a[1]).slice(0, 8);
  const fields: [string, ReactNode][] = [
    [t("Project"), r.project_name],
    [t("Model"), r.model_name],
    [t("Revision"), r.seq],
    [t("Schema"), r.schema_name],
    [t("File size"), bytes(r.file_size)],
    [t("SHA-256"), <span className="font-mono" title={r.file_sha256}>{r.file_sha256.slice(0, 12)}…</span>],
  ];
  return (
    <div className="space-y-3">
      <h2 className="text-xs font-medium text-muted">{t("Properties")}</h2>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
        {fields.map(([k, v]) => (
          <div key={k} className="col-span-2 grid grid-cols-subgrid rounded-md px-1 transition-colors hover:bg-raised">
            <dt className="text-muted">{k}</dt>
            <dd className="truncate">{v}</dd>
          </div>
        ))}
      </dl>
      <h3 className="border-t border-line/60 pt-2 text-xs font-medium text-muted">{t("Elements by class")}</h3>
      <dl className="grid grid-cols-[1fr_auto] gap-x-3 gap-y-1">
        {top.map(([cls, n]) => (
          <div key={cls} className="col-span-2 grid grid-cols-subgrid rounded-md px-1 transition-colors hover:bg-raised">
            <dt className="truncate font-mono">{cls}</dt>
            <dd className="text-right font-mono">{fmt(n, 0)}</dd>
          </div>
        ))}
      </dl>
      <p className="text-muted">{t("Select an element in the 3D view or the tree to inspect it.")}</p>
    </div>
  );
}
