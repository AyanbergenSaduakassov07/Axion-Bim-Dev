import { backendLang, useT } from "../i18n";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useSyncExternalStore } from "react";
import { api, auth, del, postForm, postJson, putJson, type InviteCreated, type InviteOut, type InvitePreview, type Me, type Member, type PersonalToken, type PersonalTokenCreated, type ProjectAuditRow, type Role, type IdsEntry, type Standards, type StandardsPack, type IdsDiff, type Gate, type GatePolicy, type Coordination, type Dashboard, type Issue, type IssueUpdate, type IssueEvent, type BcfImported, type CertificateOut, type CopilotAnswer, type CopilotStatus, type Change, type IdentityMatch, type Comparison, type FindingEvent, type Quantities, type Audit, type AuditSummary, type Element, type SpatialTree, type Finding, type FindingGroup, type Job, type Model, type Project, type Revision, type RevisionSummary } from "./client";
import type { AnalysisRun, AnalysisRunIn, Borehole, IfcSystem, Inspection, Calculation, CalculationIn, CalculationPatch, ClashComparison, ClashGroupBy, ClashGroupPage, ClashIgnoreRule, ClashResultPage, ClashRun, ClashStatus, CopilotQuery, FrameFormIn, FrameIfcIn, FrameResult, ProjectPage, ProjectPageIn, ProjectPagePatch, QueryResult, ReadQuery, StructuralAnalysis, VocabPack } from "./client";
import type { EditAction, SetPropertyOp } from "../edits/editModel";
import type { RequiredSections } from "./client";
import type { components } from "./schema";
import { AUTHOR_EVENT, authorName } from "./author";
import { canDo } from "../access";

export const useProjects = () => useQuery({ queryKey: ["projects"], queryFn: () => api<Project[]>("/projects") });

/** What the signed-in user may do in a project; nothing until the role is known. */
export const useCan = (projectId: number | undefined) => canDo(useProjects().data?.find((p) => p.id === projectId)?.role);

export const useModels = (projectId: number, enabled = true) =>
  useQuery({ queryKey: ["models", projectId], queryFn: () => api<Model[]>(`/projects/${projectId}/models`), enabled });

export const useRequiredSections = (projectId: number) =>
  useQuery({
    queryKey: ["required-sections", projectId],
    queryFn: () => api<RequiredSections>(`/projects/${projectId}/required-sections`),
  });

export const useRevisions = (modelId: number | undefined) =>
  useQuery({
    queryKey: ["revisions", modelId],
    queryFn: () => api<Revision[]>(`/models/${modelId}/revisions`),
    enabled: modelId != null,
  });

export const useRevision = (revisionId: number | undefined) =>
  useQuery({
    queryKey: ["revision", revisionId],
    queryFn: () => api<RevisionSummary>(`/revisions/${revisionId}`),
    enabled: revisionId != null,
  });

export const useAuditSummary = (auditId: number | null | undefined) =>
  useQuery({
    queryKey: ["audit", auditId],
    queryFn: () => api<AuditSummary>(`/audits/${auditId}`),
    enabled: auditId != null,
    staleTime: Infinity, // audit runs are immutable
  });

export const useRevisionAudits = (revisionId: number, enabled: boolean) =>
  useQuery({
    queryKey: ["revision", revisionId, "audits"],
    queryFn: () => api<Audit[]>(`/revisions/${revisionId}/audits`),
    enabled,
  });

/** Server-side finding filters; `identity_key` and `global_id` pick one finding or one element. */
export type FindingQuery = Partial<Record<"rule" | "severity" | "status" | "category" | "global_id" | "identity_key", string>>;
export const FINDINGS_PAGE = 50;

function findingParams(query: FindingQuery, lang: Parameters<typeof backendLang>[0], extra: Record<string, string | number> = {}) {
  const p = new URLSearchParams({ lang: backendLang(lang), ...extra } as Record<string, string>);
  for (const [k, v] of Object.entries(query)) if (v) p.set(k, v);
  return p.toString();
}

/** One page of findings; the web never asks for an unbounded list. */
export const useFindings = (auditId: number | null | undefined, query: FindingQuery = {}, opts: { page?: number; size?: number; enabled?: boolean } = {}) => {
  const { lang } = useT(); // rule texts are translated by the backend
  const { page = 0, size = FINDINGS_PAGE, enabled = true } = opts;
  const params = findingParams(query, lang, { limit: size, offset: page * size });
  return useQuery({
    queryKey: ["findings", auditId, params],
    queryFn: () => api<Finding[]>(`/audits/${auditId}/findings?${params}`),
    enabled: auditId != null && enabled,
    staleTime: Infinity,
  });
};

/** One row per rule x severity x status x category with its count: what lists and counters read. */
export const useFindingGroups = (auditId: number | null | undefined, query: FindingQuery = {}) => {
  const { lang } = useT();
  const params = findingParams(query, lang);
  return useQuery({
    queryKey: ["finding-groups", auditId, params],
    queryFn: () => api<FindingGroup[]>(`/audits/${auditId}/findings/groups?${params}`),
    enabled: auditId != null,
    staleTime: Infinity,
  });
};

export const RUNNING = new Set(["queued", "running"]);

export const useJob = (jobId: number | undefined) =>
  useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api<Job>(`/jobs/${jobId}`),
    enabled: jobId != null,
    refetchInterval: (q) => (q.state.data && !RUNNING.has(q.state.data.status) ? false : 1000),
  });

export const useTree = (revisionId: number) =>
  useQuery({
    queryKey: ["tree", revisionId],
    queryFn: () => api<SpatialTree>(`/revisions/${revisionId}/tree`),
    staleTime: Infinity, // revisions are immutable
  });

export const useElement = (revisionId: number, globalId: string | null) =>
  useQuery({
    queryKey: ["element", revisionId, globalId],
    queryFn: () => api<Element>(`/revisions/${revisionId}/elements/${encodeURIComponent(globalId!)}`),
    enabled: globalId != null,
    staleTime: Infinity,
  });

export const useComparisons = (revisionId: number | undefined) =>
  useQuery({
    queryKey: ["comparisons", revisionId],
    queryFn: () => api<Comparison[]>(`/revisions/${revisionId}/comparisons`),
    enabled: revisionId != null,
  });

// comparisons are immutable once written
export const useChanges = (comparisonId: number) =>
  useQuery({ queryKey: ["changes", comparisonId], queryFn: () => api<Change[]>(`/comparisons/${comparisonId}/changes`), staleTime: Infinity });

export const useEvents = (comparisonId: number) =>
  useQuery({ queryKey: ["events", comparisonId], queryFn: () => api<FindingEvent[]>(`/comparisons/${comparisonId}/events`), staleTime: Infinity });

export const useIdentityMatches = (comparisonId: number) =>
  useQuery({ queryKey: ["matches", comparisonId], queryFn: () => api<IdentityMatch[]>(`/comparisons/${comparisonId}/matches`) });

export function useDecideMatch(comparisonId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, decision }: { id: number; decision: "confirm" | "reject" | "clear" }) =>
      postJson<IdentityMatch>(`/comparisons/${comparisonId}/matches/${id}`, { decision }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["matches", comparisonId] }),
  });
}

/** Queue a comparison job; when it finishes the head's comparison list refreshes and shows the newest one. */
export function useRequestComparison(base: number, head: number) {
  const qc = useQueryClient();
  const m = useMutation({ mutationFn: () => postJson<{ job_id: number }>("/comparisons", { base_revision_id: base, head_revision_id: head }) });
  const job = useJob(m.data?.job_id).data;
  useEffect(() => {
    if (job?.status === "done") qc.invalidateQueries({ queryKey: ["comparisons", head] });
  }, [job?.status, head, qc]);
  const busy = m.isPending || (m.isSuccess && job?.status !== "done" && job?.status !== "error" && job?.status !== "cancelled");
  const error = m.error?.message ?? (job?.status === "error" ? job.error_message ?? "" : null);
  return { start: () => m.mutate(), busy, error, job };
}

/** Queue a fresh audit of this revision; when the job finishes the revision points at the new audit. */
export function useReaudit(revisionId: number) {
  const qc = useQueryClient();
  const m = useMutation({ mutationFn: () => postJson<{ job_id: number }>(`/revisions/${revisionId}/audits`, {}) });
  const job = useJob(m.data?.job_id).data;
  useEffect(() => {
    if (job?.status === "done") {
      qc.invalidateQueries({ queryKey: ["revision", revisionId] });
      qc.invalidateQueries({ queryKey: ["audits", revisionId] });
    }
  }, [job?.status, revisionId, qc]);
  const busy = m.isPending || (m.isSuccess && job?.status !== "done" && job?.status !== "error" && job?.status !== "cancelled");
  const error = m.error?.message ?? (job?.status === "error" ? job.error_message ?? "" : null);
  return { start: () => m.mutate(), busy, error, job };
}

export const useQuantities = (revisionId: number, query: string, enabled: boolean) =>
  useQuery({
    queryKey: ["quantities", revisionId, query],
    queryFn: () => api<Quantities>(`/revisions/${revisionId}/quantities?${query}`),
    enabled,
    staleTime: Infinity,
  });

export const useCopilotStatus = () =>
  useQuery({ queryKey: ["copilot"], queryFn: () => api<CopilotStatus>("/copilot") });

export const useCopilotAsk = (projectId: number) =>
  useMutation({
    mutationFn: ({ signal, ...body }: Omit<CopilotQuery, "project_id" | "consent"> & { consent: true; signal?: AbortSignal }) =>
      api<CopilotAnswer>("/copilot/query", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ ...body, project_id: projectId }),
        signal,
      }),
  });

export const useVocabPacks = () =>
  useQuery({ queryKey: ["vocab-packs"], queryFn: () => api<VocabPack[]>("/vocab/packs") });

export const useProjectQuery = (projectId: number) =>
  useMutation({ mutationFn: (body: ReadQuery) => postJson<QueryResult>(`/projects/${projectId}/query`, body) });

export const useIssues = (modelId: number | undefined) =>
  useQuery({ queryKey: ["issues", modelId], queryFn: () => api<Issue[]>(`/models/${modelId}/issues`), enabled: modelId != null });

export const useIssueHistory = (modelId: number, identityKey: string, enabled: boolean) =>
  useQuery({
    queryKey: ["issue-history", modelId, identityKey],
    queryFn: () => api<IssueEvent[]>(`/models/${modelId}/issues/${identityKey}/history`),
    enabled,
  });

export { authorName, saveAuthorIfEdited, setAuthorName } from "./author";
/** Re-renders when the name is typed anywhere on the page (the certificate button waits for it). */
export function useAuthorName(): string {
  return useSyncExternalStore((onChange) => {
    window.addEventListener(AUTHOR_EVENT, onChange);
    return () => window.removeEventListener(AUTHOR_EVENT, onChange);
  }, authorName, authorName);
}

export function useUpdateIssues(modelId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: IssueUpdate) => putJson<{ updated: number }>(`/models/${modelId}/issues`, { author: authorName() || null, ...body }),
    onSuccess: () =>
      Promise.all(["issues", "issue-history", "dashboard", "gate"].map((k) => qc.invalidateQueries({ queryKey: k === "issues" ? [k, modelId] : [k] }))),
  });
}

/** "Overdue" is judged against the viewer's calendar day, not the server's. */
const TZ = Intl.DateTimeFormat().resolvedOptions().timeZone;

export const dashboardQuery = (projectId: number) => ({
  queryKey: ["dashboard", projectId],
  queryFn: () => api<Dashboard>(`/projects/${projectId}/dashboard?tz=${encodeURIComponent(TZ)}`),
});
export const useDashboard = (projectId: number) => useQuery(dashboardQuery(projectId));

export const useModel = (modelId: number, enabled = true) => useQuery({ queryKey: ["model", modelId], queryFn: () => api<Model>(`/models/${modelId}`), enabled });

export const useCanModel = (modelId: number | undefined) => useCan(useModel(modelId ?? 0, modelId != null).data?.project_id);

export const useIdsLibrary = (projectId: number | undefined) =>
  useQuery({ queryKey: ["ids", projectId], queryFn: () => api<IdsEntry[]>(`/projects/${projectId}/ids`), enabled: projectId != null });

export const addIds = (projectId: number, file: File) => {
  const form = new FormData();
  form.append("file", file);
  form.append("name", file.name.replace(/\.(ids|xml)$/i, ""));
  return postForm<IdsEntry>(`/projects/${projectId}/ids`, form);
};

export function useIdsMutations(projectId: number) {
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ["ids", projectId] });
  return {
    add: useMutation({ mutationFn: (file: File) => addIds(projectId, file), onSuccess: refresh }),
    setDefault: useMutation({
      mutationFn: ({ id, is_default }: { id: number; is_default: boolean }) =>
        putJson<IdsEntry[]>(`/projects/${projectId}/ids/${id}/default`, { is_default }),
      onSuccess: refresh,
    }),
    rename: useMutation({
      mutationFn: ({ id, name }: { id: number; name: string }) =>
        api<IdsEntry>(`/projects/${projectId}/ids/${id}`, { method: "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify({ name }) }),
      onSuccess: refresh,
    }),
    remove: useMutation({
      mutationFn: (id: number) => api<void>(`/projects/${projectId}/ids/${id}`, { method: "DELETE" }),
      onSuccess: refresh,
    }),
  };
}

export const useStandardsPacks = () => useQuery({ queryKey: ["standards-packs"], queryFn: () => api<StandardsPack[]>("/standards/packs"), staleTime: Infinity });

export const useLoin = (packId: string, enabled: boolean) =>
  useQuery({
    queryKey: ["standards-loin", packId],
    queryFn: () => api<components["schemas"]["LoinOut"]>(`/standards/packs/${encodeURIComponent(packId)}/loin`),
    enabled,
    staleTime: Infinity,
  });

export const useStandards = (projectId: number) =>
  useQuery({ queryKey: ["standards", projectId], queryFn: () => api<Standards>(`/projects/${projectId}/standards`) });

export function useSetStandards(projectId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sel: components["schemas"]["StandardsIn"]) => putJson<Standards>(`/projects/${projectId}/standards`, sel),
    onSuccess: (d) => {
      qc.setQueryData(["standards", projectId], d);
      void qc.invalidateQueries({ queryKey: ["projects"] });
    },
  });
}

export const useGate = (auditId: number) => useQuery({ queryKey: ["gate", auditId], queryFn: () => api<Gate>(`/audits/${auditId}/gate`) });

export function usePrecheck(auditId: number) {
  const { lang } = useT();
  return useQuery({
    queryKey: ["gate", "precheck", auditId, lang],
    queryFn: () => api<components["schemas"]["PreCheck"]>(`/audits/${auditId}/precheck?lang=${backendLang(lang)}`),
  });
}

export const useCertificates = (auditId: number) =>
  useQuery({ queryKey: ["certificates", auditId], queryFn: () => api<CertificateOut[]>(`/audits/${auditId}/certificates`) });

export function useIssueCertificate(auditId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (issued_by: string) => postJson<CertificateOut>(`/audits/${auditId}/certificates`, { issued_by }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["certificates", auditId] }),
  });
}

export const useCoordination = (projectId: number, stage = "") =>
  useQuery({ queryKey: ["gate", "coordination", projectId, stage], queryFn: () => api<Coordination>(`/projects/${projectId}/coordination${stage && `?stage=${stage}`}`) });

export const useGatePolicy = (projectId: number, stage = "") =>
  useQuery({ queryKey: ["gate-policy", projectId, stage], queryFn: () => api<GatePolicy>(`/projects/${projectId}/gate-policy${stage && `?stage=${stage}`}`) });

/** `stage` "" saves the project default; a stage saves that stage's own policy (D-45). */
export function useSetGatePolicy(projectId: number, stage = "") {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (policy: GatePolicy) => putJson<GatePolicy>(`/projects/${projectId}/gate-policy${stage && `?stage=${stage}`}`, policy),
    onSuccess: () => Promise.all([qc.invalidateQueries({ queryKey: ["gate-policy", projectId] }), qc.invalidateQueries({ queryKey: ["gate"] })]),
  });
}

export function useSetStage(revisionId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (stage: string | null) => putJson<Revision>(`/revisions/${revisionId}/stage`, { stage }),
    onSuccess: () => Promise.all([qc.invalidateQueries({ queryKey: ["gate"] }), qc.invalidateQueries({ queryKey: ["revisions"] })]),
  });
}

export const useIdsDiff = (projectId: number, head: number | undefined, base: number | undefined) =>
  useQuery({
    queryKey: ["ids-diff", projectId, head, base],
    queryFn: () => api<IdsDiff>(`/projects/${projectId}/ids/${head}/diff?against=${base}`),
    enabled: head != null && base != null && head !== base,
    staleTime: Infinity, // library files are content-addressed
  });

// P17 edit actions.
export const useEdits = (modelId: number | undefined) =>
  useQuery({ queryKey: ["edits", modelId], queryFn: () => api<EditAction[]>(`/models/${modelId}/edits`), enabled: modelId != null });

export function useEditMutations(modelId: number) {
  const qc = useQueryClient();
  const refresh = () => Promise.all(["edits", "revisions"].map((k) => qc.invalidateQueries({ queryKey: [k, modelId] })));
  const step = (path: string, body: unknown = {}) => postJson<EditAction>(path, body);
  return {
    propose: useMutation({ mutationFn: (op: SetPropertyOp) => step(`/models/${modelId}/edits`, op), onSuccess: refresh }),
    approve: useMutation({ mutationFn: (a: EditAction) => step(`/edits/${a.id}/approve`, { preview_digest: a.preview_digest }), onSuccess: refresh }),
    apply: useMutation({ mutationFn: (a: EditAction) => step(`/edits/${a.id}/apply`), onSuccess: refresh }),
    reject: useMutation({ mutationFn: (a: EditAction) => step(`/edits/${a.id}/reject`), onSuccess: refresh }),
    undo: useMutation({ mutationFn: (a: EditAction) => step(`/edits/${a.id}/undo`), onSuccess: refresh }),
  };
}

export const useClashRuns = (projectId: number) =>
  useQuery({ queryKey: ["clash-runs", projectId], queryFn: () => api<ClashRun[]>(`/projects/${projectId}/clash-runs`) });

export type ClashFilter = { status?: ClashStatus; group_by?: ClashGroupBy; group?: string };

export const useClashResults = (runId: number | undefined, limit: number, filter: ClashFilter = {}, offset = 0) =>
  useQuery({
    queryKey: ["clash-results", runId, limit, offset, filter],
    queryFn: () => {
      const q = new URLSearchParams({ limit: String(limit), offset: String(offset) });
      for (const [k, v] of Object.entries(filter)) if (v != null) q.set(k, v);
      return api<ClashResultPage>(`/clash-runs/${runId}/results?${q}`);
    },
    enabled: runId != null,
  });

export const useClashGroups = (runId: number, by: ClashGroupBy, limit: number, offset = 0) =>
  useQuery({
    queryKey: ["clash-groups", runId, by, limit, offset],
    queryFn: () => api<ClashGroupPage>(`/clash-runs/${runId}/groups?by=${by}&limit=${limit}&offset=${offset}`),
  });

export const useClashCompare = (runId: number) =>
  useQuery({ queryKey: ["clash-compare", runId], queryFn: () => api<ClashComparison>(`/clash-runs/${runId}/compare`) });

export function useSetClashStatus(projectId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { clash_key: string; status: "approved" | null }) => putJson<null>(`/projects/${projectId}/clash-status`, body),
    onSuccess: () => Promise.all(["clash-results", "clash-groups"].map((k) => qc.invalidateQueries({ queryKey: [k] }))),
  });
}

export const useRunClash = (projectId: number) =>
  useMutation({
    mutationFn: (body: {
      tolerance_m?: number;
      mode?: ClashRun["mode"];
      clearance_m?: number;
      model_pairs?: [number, number][] | null;
      pair_settings?: ClashRun["pair_settings"];
      ignore_rules?: ClashIgnoreRule[];
      a_classes?: string[] | null;
      b_classes?: string[] | null;
      zone_names?: string[] | null;
    }) => postJson<{ job_id: number }>(`/projects/${projectId}/clash-runs`, body),
  });

/** Import a BCF 2.1 / 3.0 zip into the model's issues. */
export function useImportBcf(modelId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      if (authorName()) form.append("author", authorName());
      return postForm<BcfImported>(`/models/${modelId}/issues/bcf`, form);
    },
    onSuccess: () =>
      Promise.all(["issues", "issue-history", "dashboard", "gate"].map((k) => qc.invalidateQueries({ queryKey: k === "issues" ? [k, modelId] : [k] }))),
  });
}

/** Track one clash in the issues workflow (assignee and due date optional). */
export function useClashToIssue(runId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { clash_key: string; assignee?: string | null; due_date?: string | null }) =>
      postJson<{ issues: number }>(`/clash-runs/${runId}/issues`, {
        clash_keys: [body.clash_key],
        assignee: body.assignee || null,
        due_date: body.due_date || null,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["clash-results"] }),
  });
}

export const useAnalysisRuns = (revisionId: number) =>
  useQuery({ queryKey: ["analysis-runs", revisionId], queryFn: () => api<AnalysisRun[]>(`/revisions/${revisionId}/analysis-runs`) });

export const useRunAnalysis = (revisionId: number) =>
  useMutation({ mutationFn: (body: AnalysisRunIn) => postJson<{ job_id: number }>(`/revisions/${revisionId}/analysis-runs`, body) });

// P21 team login: account, invites, members, project audit log
export const useMe = (enabled = true) =>
  useQuery({ queryKey: ["me", auth.token()], queryFn: () => api<Me>("/me"), enabled });

export const useInvite = (code: string) =>
  useQuery({ queryKey: ["invite", code], queryFn: () => api<InvitePreview>(`/invites/${encodeURIComponent(code)}`), retry: false });

export const useMyTokens = () => useQuery({ queryKey: ["me", "tokens"], queryFn: () => api<PersonalToken[]>("/me/tokens") });

export function useTokenActions() {
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ["me", "tokens"] });
  return {
    create: useMutation({
      mutationFn: (body: { label: string; days: number | null }) => postJson<PersonalTokenCreated>("/me/tokens", body),
      onSuccess: refresh,
    }),
    revoke: useMutation({ mutationFn: (id: number) => del(`/me/tokens/${id}`), onSuccess: refresh }),
  };
}

export const useMembers = (projectId: number) =>
  useQuery({ queryKey: ["members", projectId], queryFn: () => api<Member[]>(`/projects/${projectId}/members`) });

export const useInvites = (projectId: number, enabled: boolean) =>
  useQuery({ queryKey: ["invites", projectId], queryFn: () => api<InviteOut[]>(`/projects/${projectId}/invites`), enabled });

export const useProjectAuditLog = (projectId: number, enabled: boolean) =>
  useQuery({
    queryKey: ["audit-log", projectId],
    queryFn: () => api<ProjectAuditRow[]>(`/projects/${projectId}/audit-log?limit=200`),
    enabled,
  });

export function useMemberActions(projectId: number) {
  const qc = useQueryClient();
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["members", projectId] });
    qc.invalidateQueries({ queryKey: ["invites", projectId] });
    qc.invalidateQueries({ queryKey: ["audit-log", projectId] });
    qc.invalidateQueries({ queryKey: ["projects"] }); // the caller's own role may have changed
  };
  return {
    setRole: useMutation({
      mutationFn: ({ userId, role }: { userId: number; role: Role }) => putJson(`/projects/${projectId}/members/${userId}`, { role }),
      onSuccess: refresh,
    }),
    remove: useMutation({ mutationFn: (userId: number) => del(`/projects/${projectId}/members/${userId}`), onSuccess: refresh }),
    invite: useMutation({ mutationFn: (role: Role) => postJson<InviteCreated>(`/projects/${projectId}/invites`, { role }), onSuccess: refresh }),
    revokeInvite: useMutation({ mutationFn: (id: number) => del(`/projects/${projectId}/invites/${id}`), onSuccess: refresh }),
  };
}

export function useDeleteProject(projectId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => del(`/projects/${projectId}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  });
}

// P24 calculation register (C1)
export const useCalculations = (projectId: number) =>
  useQuery({ queryKey: ["calculations", projectId], queryFn: () => api<Calculation[]>(`/projects/${projectId}/calculations`) });

export const useElementCalculations = (revisionId: number | undefined, globalId: string | null) =>
  useQuery({
    queryKey: ["calculations", "element", revisionId, globalId],
    queryFn: () => api<Calculation[]>(`/revisions/${revisionId}/elements/${encodeURIComponent(globalId!)}/calculations`),
    enabled: revisionId != null && globalId != null,
  });

export function useCalculationMutations(projectId: number) {
  const qc = useQueryClient();
  const base = `/projects/${projectId}/calculations`;
  const refresh = () => qc.invalidateQueries({ queryKey: ["calculations"] });
  const attach = (id: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return postForm<Calculation>(`${base}/${id}/files`, form);
  };
  return {
    create: useMutation({ mutationFn: (body: CalculationIn) => postJson<Calculation>(base, body), onSuccess: refresh }),
    update: useMutation({
      mutationFn: ({ id, patch }: { id: number; patch: CalculationPatch }) =>
        api<Calculation>(`${base}/${id}`, { method: "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify(patch) }),
      onSuccess: refresh,
    }),
    attach: useMutation({ mutationFn: ({ id, file }: { id: number; file: File }) => attach(id, file), onSuccess: refresh }),
  };
}

// P24 project pages (T9)
export const usePages = (projectId: number, enabled = true) =>
  useQuery({ queryKey: ["pages", projectId], queryFn: () => api<ProjectPage[]>(`/projects/${projectId}/pages`), enabled });

export function usePageMutations(projectId: number) {
  const qc = useQueryClient();
  const base = `/projects/${projectId}/pages`;
  const queryKey = ["pages", projectId];
  const refresh = () => qc.invalidateQueries({ queryKey });
  const scope = { id: `pages:${projectId}` }; // pending writes finish in order, even when the editor unmounts
  return {
    create: useMutation({ mutationFn: (body: ProjectPageIn) => postJson<ProjectPage>(base, body), onSuccess: refresh }),
    update: useMutation({
      scope,
      mutationFn: ({ id, patch }: { id: number; patch: ProjectPagePatch }) =>
        api<ProjectPage>(`${base}/${id}`, { method: "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify(patch) }),
      onSuccess: (page) => {
        qc.setQueryData<ProjectPage[]>(queryKey, (pages) => pages?.map((p) => p.id === page.id ? page : p));
        return refresh();
      },
    }),
    remove: useMutation({ scope, mutationFn: (id: number) => del(`${base}/${id}`), onSuccess: refresh }),
  };
}

// P24 inspector, systems and geotechnics (T1 endpoints)
export const useInspect = (revisionId: number | undefined, globalId: string | null) =>
  useQuery({
    queryKey: ["inspect", revisionId, globalId],
    queryFn: () => api<Inspection>(`/revisions/${revisionId}/elements/${encodeURIComponent(globalId!)}/inspect`),
    enabled: revisionId != null && globalId != null,
    staleTime: Infinity,
  });

export const useSystems = (revisionId: number | undefined) =>
  useQuery({ queryKey: ["systems", revisionId], queryFn: () => api<IfcSystem[]>(`/revisions/${revisionId}/systems`), enabled: revisionId != null, staleTime: Infinity });

export const useGeotechnics = (revisionId: number | undefined) =>
  useQuery({ queryKey: ["geotechnics", revisionId], queryFn: () => api<Borehole[]>(`/revisions/${revisionId}/geotechnics`), enabled: revisionId != null, staleTime: Infinity });

export const useStructuralAnalysis = (revisionId: number | undefined) =>
  useQuery({
    queryKey: ["structural", revisionId],
    queryFn: () => api<StructuralAnalysis>(`/revisions/${revisionId}/structural`),
    enabled: revisionId != null,
    staleTime: Infinity,
  });

export const useFrameAnalysis = (projectId: number) =>
  useMutation({
    mutationFn: (body: FrameFormIn | FrameIfcIn) => postJson<FrameResult>(`/projects/${projectId}/frame-analysis`, body),
  });
