import { useQueries, type UseQueryResult } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";
import { api, type ClashResult, type RevisionSummary } from "../../api/client";
import { useT } from "../../i18n";
import { btn, ErrorState } from "../../ui";
import { elementKey, type RevisionFile } from "../../viewer/scene";
import { CLASH_COLORS, SOFT_COLOR, ZONE_LOOK, type FocusRef } from "../../viewer/viewer";
import { Viewport, type FocusResult } from "../../viewer/Viewport";
import { elementLabel, GlobalIdCopy } from "../element-label";

type Delivery = { revisionId: number; name: string };
type ClashSide = Delivery & FocusRef & { ifcClass: string; storey: string | null; elementName?: string | null };
/** `georef` is the coordination verdict for the latest revisions; shown as a note, never blocking (P20 deferred 4). */
export type SceneRequest = {
  revisions: Delivery[];
  sides?: ClashSide[];
  georef?: "warning" | "fail";
  /** Zones runs only: whether the element sits inside the space or crosses its boundary. */
  zone?: ClashResult["kind"];
};

export function clashScene(result: ClashResult, georef?: SceneRequest["georef"]): SceneRequest {
  const zone = result.reason != null ? result.kind : undefined; // only zones runs give a reason
  const sides: ClashSide[] = [
    {
      revisionId: result.a_revision_id, globalId: result.a_global_id, name: result.a_model,
      ifcClass: result.a_ifc_class, storey: result.a_storey, elementName: result.a_element_name,
      ...(zone && ZONE_LOOK),
    },
    {
      revisionId: result.b_revision_id, globalId: result.b_global_id, name: result.b_model,
      ifcClass: result.b_ifc_class, storey: result.b_storey, elementName: result.b_element_name,
      ...(zone === "soft" && { color: SOFT_COLOR }),
    },
  ];
  const revisions = [...new Map(sides.map((side) => [side.revisionId, side])).values()];
  return { revisions, sides, georef, zone };
}

const combine = (queries: UseQueryResult<RevisionSummary>[]) => ({
  files: queries.flatMap(({ data }): RevisionFile[] => data ? [{
    revisionId: data.id,
    fileUrl: `/api/v1/revisions/${data.id}/file`,
    sha: data.file_sha256,
  }] : []),
  error: queries.find((q) => q.isError)?.error,
});

export function ClashViewer({ scene, close }: { scene: SceneRequest; close: () => void }) {
  const { t } = useT();
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  const [focused, setFocused] = useState<Map<string, FocusResult>>();
  const { files, error } = useQueries({
    queries: scene.revisions.map(({ revisionId }) => ({
      queryKey: ["revision", revisionId],
      queryFn: () => api<RevisionSummary>(`/revisions/${revisionId}`),
    })),
    combine,
  });

  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);

  return (
    <dialog
      ref={dialog}
      aria-labelledby={title}
      className="fixed inset-0 m-auto max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-6xl rounded border border-line bg-panel p-3 text-fg shadow-xl backdrop:bg-black/60"
      onCancel={(e) => { e.preventDefault(); close(); }}
    >
      <header className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 id={title} className="font-semibold">{scene.sides ? t("Clash in 3D") : t("Project in 3D")}</h2>
        <button type="button" className={btn} onClick={close} autoFocus>{t("Close 3D viewer")}</button>
      </header>
      {scene.georef && (
        <p role="status" className="mb-2 text-xs text-sev-high">
          {scene.georef === "fail"
            ? t("Georeferencing failed on the latest revisions: the models may be misplaced relative to each other here.")
            : t("Georeferencing warning: site references differ or are missing.")}
        </p>
      )}
      {scene.sides ? (
        <ClashLegend sides={scene.sides} zone={scene.zone} focused={focused} />
      ) : (
        <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
          {scene.revisions.map(({ revisionId, name }) => <li key={revisionId}>{name}</li>)}
        </ul>
      )}
      {error ? <ErrorState error={error} /> : files.length < scene.revisions.length ? (
        <p role="status" className="py-8 text-center text-sm text-muted">{t("Preparing 3D model…")}</p>
      ) : (
        <Viewport files={files} focus={scene.sides} onFocus={setFocused} className="h-[60dvh] min-h-64" />
      )}
    </dialog>
  );
}

type LegendProps = { sides: ClashSide[]; zone?: SceneRequest["zone"]; focused?: Map<string, FocusResult> };

function ClashLegend({ sides, zone, focused }: LegendProps) {
  const { t } = useT();
  return (
    <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
      {sides.map((side, index) => {
        const key = elementKey(side);
        const status = focused?.get(key);
        const role = zone ? (index === 0 ? t("Zone") : t(zone === "soft" ? "Inside zone" : "Crosses boundary")) : index === 0 ? "A" : "B";
        const label = `${role} · ${side.name}`;
        return (
          <li key={index}>
            <div className="flex flex-wrap items-center gap-1">
              <span className="size-2 rounded-full" style={{ backgroundColor: side.color ?? CLASH_COLORS[index], opacity: side.opacity }} aria-hidden />
              <span>{label}</span>
              <span>· {elementLabel(t, { name: side.elementName, ifcClass: side.ifcClass, storey: side.storey })}</span>
              {status && status !== "ok" && (
                <span role="status" className="text-sev-high">{t("{side} has no renderable geometry.", { side: label })}</span>
              )}
            </div>
            <GlobalIdCopy value={side.globalId} t={t} />
          </li>
        );
      })}
    </ul>
  );
}
