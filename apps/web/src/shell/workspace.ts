import { matchPath, useLocation } from "react-router";
import { useModel, useRevision } from "../api/queries";

export interface Workspace {
  projectId?: number;
  modelId?: number;
  revisionId?: number;
  seq?: number;
  schema?: string;
}

/** Where the user is (project / model / revision), read from the URL so the shell works above every page. */
export function useWorkspace(): Workspace {
  const { pathname, search } = useLocation();
  const num = (v: string | null | undefined) => (v ? Number(v) : undefined);
  const revisionId = num(matchPath("/revisions/:id/*", pathname)?.params.id);
  const routeModel = num(matchPath("/models/:id/*", pathname)?.params.id);
  const routeProject = num(matchPath("/projects/:id/*", pathname)?.params.id);
  const rev = useRevision(revisionId).data;
  const model = useModel(routeModel ?? 0, routeModel != null).data;
  const modelId = routeModel ?? rev?.model_id ?? (routeProject ? num(new URLSearchParams(search).get("model")) : undefined);
  return {
    projectId: routeProject ?? rev?.project_id ?? model?.project_id,
    modelId,
    revisionId,
    seq: rev?.seq,
    schema: rev?.schema_name,
  };
}
