import { LoaderCircle } from "lucide-react";
import { useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { createViewer, type FocusResult, type Viewer } from "./viewer";
import { useT } from "../i18n";
import { handleViewKey, ViewControls } from "./ViewControls";
import type { ElementRef, RevisionFile } from "./scene";
import { IsActivePageContext, useRegisterViewer } from "../shell/activeViewer";

export type { FocusResult, Viewer } from "./viewer";

type State = { kind: "loading"; progress: number } | { kind: "ready" } | { kind: "error"; message: string };

type Props = {
  onViewer?: (v: Viewer | null) => void;
  onFocus?: (result: Map<string, FocusResult>) => void;
  className?: string;
  overlay?: ReactNode;
} & (
  | { fileUrl: string; sha: string; files?: never; focus?: never }
  | { files: readonly RevisionFile[]; focus?: readonly ElementRef[]; fileUrl?: never; sha?: never }
);

/** Owns a scene from mount to disposal, with the same navigation for single and federated views. */
export function Viewport({ fileUrl, sha, files, focus, onViewer, onFocus, className = "", overlay }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<State>({ kind: "loading", progress: 0 });
  const [viewer, setViewer] = useState<Viewer | null>(null);
  const [reveal, setReveal] = useState<{ shown: number; total: number } | null>(null);
  const handlers = useRef({ onViewer, onFocus });
  handlers.current = { onViewer, onFocus };

  useEffect(() => {
    let live = true;
    let mounted: Viewer | undefined;
    setState({ kind: "loading", progress: 0 });

    const initialize = async () => {
      const v = createViewer(el.current!);
      mounted = v;
      setReveal(null);
      v.onReveal((shown, total) => live && setReveal(shown < total ? { shown, total } : null));
      const progress = (p: number) => {
        if (live) setState({ kind: "loading", progress: p });
      };
      if (files) await v.loadRevisions(files, progress);
      else await v.load(fileUrl!, sha!, progress);
      if (!live) return;
      const result = focus && await v.focusElements(focus);
      if (!live) return;
      if (result) handlers.current.onFocus?.(result);
      setState({ kind: "ready" });
      setViewer(v);
      handlers.current.onViewer?.(v);
    };
    initialize().catch((error: unknown) => {
      if (!live) return;
      setState({ kind: "error", message: error instanceof Error ? error.message : String(error) });
      mounted?.dispose();
    });
    return () => {
      live = false;
      setViewer(null);
      handlers.current.onViewer?.(null);
      mounted?.dispose();
    };
  }, [fileUrl, sha, files, focus]);

  useRegisterViewer(viewer); // the command line drives the visible view
  const isActivePage = useContext(IsActivePageContext);
  useEffect(() => viewer?.setPaused(!isActivePage), [viewer, isActivePage]);

  const extent = files && viewer?.sectionExtent();
  const { t } = useT();
  return (
    <div className={`relative overflow-hidden rounded border border-line bg-panel ${className}`}>
      <div
        ref={el}
        className="absolute inset-0 focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent"
        aria-label={t("3D model viewer. Arrow keys orbit, Shift+arrows pan, plus and minus zoom, F fits the model.")}
        role="application"
        tabIndex={0}
        onKeyDown={(e) => viewer && handleViewKey(viewer, e) && e.preventDefault()}
      />
      {state.kind === "loading" && (
        <div className="absolute inset-0 flex items-center justify-center gap-2 text-sm text-muted" aria-live="polite">
          <LoaderCircle size={16} className="animate-spin text-accent" aria-hidden />
          {t("Preparing 3D model…")}{state.progress > 0 && ` ${Math.round(Math.min(state.progress, 1) * 100)}%`}
        </div>
      )}
      {state.kind === "error" && (
        <div role="alert" className="absolute inset-0 flex items-center justify-center p-4 text-center text-sm text-sev-critical">
          {state.message}
        </div>
      )}
      {state.kind === "ready" && (
        <div className="pointer-events-none absolute inset-0 flex flex-col">
          <div className="relative min-h-0 flex-1">
            {overlay}
            {reveal && (
              <p role="status" className="absolute left-2 top-2 rounded border border-line bg-panel/90 px-2 py-1 text-xs text-muted">
                {t("Large model: showing it storey by storey ({shown} of {total} elements).", reveal)}
              </p>
            )}
          </div>
          {viewer && <ViewControls viewer={viewer} extent={extent} />}
        </div>
      )}
    </div>
  );
}

/** Focus `globalId` whenever it or the viewer changes (a pick made while loading applies once ready). */
export function useFocus(viewer: Viewer | null, globalId: string | null | undefined) {
  const [result, setResult] = useState<FocusResult | null>(null);
  useEffect(() => {
    setResult(null);
    if (!viewer || !globalId) return;
    let live = true;
    viewer.focus(globalId)
      .then((r) => live && setResult(r))
      .catch((e: Error) => {
        if (live) console.warn("[viewer] focus failed", e); // after dispose the model is gone: expected
      });
    return () => {
      live = false;
    };
  }, [viewer, globalId]);
  return result;
}

