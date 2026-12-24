// Thin fetch client. Types are generated from the backend OpenAPI (npm run gen:api).
import type { components } from "./schema";
import { TABS_STORAGE } from "../shell/tabs.ts";

type S = components["schemas"];
export type Project = S["ProjectRoleOut"];
export type Model = S["ModelOut"];
export type SectionCode = S["SectionCode"];
export type RequiredSections = S["RequiredSectionsOut"];
export type Revision = S["RevisionOut"];
export type RevisionSummary = S["RevisionSummary"];
export type Audit = S["AuditOut"];
export type Finding = S["FindingOut"];
export type FindingGroup = S["FindingGroupOut"];
export type Job = S["JobOut"];
export type SpatialTree = S["SpatialTree"];
export type Me = S["MeOut"];
export type Session = S["SessionOut"];
export type InvitePreview = S["InvitePreview"];
export type InviteAccepted = S["InviteAccepted"];
export type InviteCreated = S["InviteCreated"];
export type InviteOut = S["InviteOut"];
export type Member = S["ProjectMemberOut"];
export type Role = Member["role"];
export type PersonalToken = S["PersonalTokenOut"];
export type PersonalTokenCreated = S["PersonalTokenCreated"];
export type ProjectAuditRow = S["ProjectAuditRow"];
export type TreeElement = S["TreeElement"];
export type Element = S["Element"];
export type Change = S["ChangeOut"];
export type IdentityMatch = S["IdentityMatchOut"];
export type FindingEvent = S["FindingEventOut"];
export type CopilotStatus = S["CopilotStatus"];
export type CopilotAnswer = S["CopilotAnswer"];
export type CopilotQuery = S["CopilotQuery"];
export type VocabPack = S["VocabPack"];
export type VocabField = S["VocabField"];
export type ReadQuery = S["ReadQuery"];
export type Predicate = S["Predicate"];
export type QueryResult = S["QueryResult"];
export type QueryRefusal = S["QueryRefusalDetail"];
export type Citation = S["CitationOut"];
export type Issue = S["IssueOut"];
export type Dashboard = S["Dashboard"];
export type IssueUpdate = S["IssueUpdate"];
export type IssueEvent = S["IssueEvent"];
export type BcfImported = S["BcfImported"];
export type CertificateOut = S["CertificateOut"];
export type IdsEntry = S["IdsEntry"];
export type StandardsPack = S["PackOut"];
export type Standards = S["StandardsOut"];
export type Gate = S["GateOut"];
export type IdsDiff = S["IdsDiff"];
export type GatePolicy = S["GatePolicyIO"];
export type Coordination = S["Coordination"];
export type ClashRun = S["ClashRunOut"];
export type ClashResult = S["ClashResultOut"];
export type ClashResultPage = S["ClashResultPage"];
export type ClashGroupPage = S["ClashGroupPage"];
export type ClashComparison = S["ClashComparison"];
export type ClashIgnoreRule = S["ClashIgnoreRule"];
export type ClashStatus = ClashResult["status"];
export type ClashGroupBy = ClashGroupPage["by"];
export type AnalysisRun = S["AnalysisRunOut"];
export type AnalysisRunIn = S["AnalysisRunIn"];

export type ComparisonSummary = {
  changes: Record<string, number>;
  changes_by_class: Record<string, Record<string, number>>;
  events: Record<string, number>;
  mhi: {
    base: number | null; head: number | null; delta: number | null; dimensions: Record<string, number>;
    comparable?: boolean; // false when the revisions were scored against different requirement sets (G-06)
    requirement_sets?: (string | null)[];
  };
  impact: { global_id: string; element_name: string | null; rule_id: string; event: string; paths: string[] }[];
  ids_mismatch: boolean;
  ruleset_mismatch: boolean;
  unstable_classes: string[];
  uncertain_global_ids: string[];
  identity?: { suggested: number; confirmed: number; ambiguous: number }; // absent before P22
};
export type Comparison = Omit<S["ComparisonOut"], "summary_json"> & { summary_json: ComparisonSummary };

export type QuantityRow = S["QuantityRow"];
export type QuantityDelta = S["QuantityDelta"];
export type Quantities = S["QuantitiesOut"];

export type Dimension = {
  score: number | null;
  passed: number;
  failed: number;
  warnings: number;
  not_evaluated: number;
  insufficient_data?: number; // absent in legacy audits
  errors: number;
  weight: number;
  effective_weight: number;
  contribution: number;
};
export type Mhi = {
  score: number | null;
  coverage: number | null;
  blocked: boolean;
  blocking: string[];
  dimensions: Record<string, Dimension>;
  notes: string[];
  config_version: string;
  entity_coverage?: number | null; // share of model elements reached by class-specific checks; absent in legacy audits
  label?: string | null; // "partial" when entity_coverage is below 50 %
  score_low?: number | null; // unevaluated checks counted as failed (MHI v2, D-60); absent in older audits
  score_high?: number | null; // unevaluated checks counted as passed
  requirement_set?: RequirementSet | null; // what the score was computed against (G-06)
};
export type RequirementSet = { id: string; config: string; ruleset: string; ids_hash: string | null; packs: string[] };
export type RuleMeta = {
  id: string; version: string; name: string; description: string; dimension: string;
  category: string; severity: string; scope: "model" | "element"; applies_to: string[];
  required_inputs?: string[];
  source?: {
    kind: "ifc_spec" | "ids" | "project_rule" | "heuristic" | "unknown";
    reference: string | null; edition?: string | null; clause?: string | null; uri?: string | null;
    review?: "draft" | "specialist_reviewed" | null; // KZ design-code rules stay draft until a specialist checks them
  };
};
export type AuditSummary = {
  mhi: Mhi;
  rules: RuleMeta[];
  reproducibility: Record<string, unknown>;
  counts: Record<string, Partial<Record<Finding["status"], number>>>;
  completeness: S["CompletenessOut"] | null;
  evidence_manifest: Record<string, unknown> | null;
  evidence_manifest_sha256: string | null;
  conformance: Record<string, unknown> | null;
  ids_version_mismatch?: string | null;
  packs?: S["PackCheckedOut"][]; // standards packs as recorded in the audit
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const BASE = "/api/v1";
const TOKEN_KEY = "axiom.token";

/** Bearer token for auth-on servers (P18 R5); per tab, so closing the tab signs out. Auth-off servers need none. */
let token: string | null = (() => {
  try {
    return sessionStorage.getItem(TOKEN_KEY);
  } catch {
    return null; // storage blocked: the token then lives only in memory
  }
})();
let signInNeeded = false;
/** Why the sign-in screen is showing: a session that stopped working gets a notice, a first visit does not. */
let expired = false;
/** The current token has had at least one request accepted, so a later 401 means it expired or was revoked. */
let accepted = token != null; // a stored token came from an earlier sign-in in this tab
/** Who held the session in this tab (password sign-in name); null when unknown, e.g. an API token. */
const OWNER_KEY = "axiom.owner";
let owner: string | null = (() => {
  try {
    return sessionStorage.getItem(OWNER_KEY);
  } catch {
    return null;
  }
})();
/** Bumps whenever the page must be rebuilt: only the same known user re-authenticating after expiry keeps it. */
let epoch = 0;
const listeners = new Set<() => void>();
const notify = () => listeners.forEach((l) => l());

/** Short one-way digest (cyrb53) so a token-only session gets its own storage scope without storing the token. */
function digest(text: string): string {
  let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
  for (let i = 0; i < text.length; i++) {
    const c = text.charCodeAt(i);
    h1 = Math.imul(h1 ^ c, 2654435761);
    h2 = Math.imul(h2 ^ c, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36);
}

/** Chats and open tabs belong to the session that wrote them; drop only the departing scope's, other tabs keep theirs. */
function clearScope(scope: string) {
  const chats = `axiom.chats.${scope}.`;
  try {
    const keys = Array.from({ length: localStorage.length }, (_, i) => localStorage.key(i) ?? "");
    for (const k of keys) if (k.startsWith(chats) && /^\d+$/.test(k.slice(chats.length))) localStorage.removeItem(k);
    localStorage.removeItem(`${TABS_STORAGE}.${scope}`);
  } catch {
    // storage blocked or absent: nothing was saved
  }
}

export const auth = {
  subscribe(l: () => void) {
    listeners.add(l);
    return () => void listeners.delete(l);
  },
  token: () => token,
  signInNeeded: () => signInNeeded,
  expired: () => expired,
  epoch: () => epoch,
  /** Suffix for browser-stored per-user data (chats, tabs, author name), so one account never reads or writes another's. */
  /** Named sign-ins scope by "n:"+name (kept across expiry); token-only sign-ins by "t:"+digest of the token; "-" when signed out. */
  scope: () => (owner ? `n:${encodeURIComponent(owner)}` : token ? `t:${digest(token)}` : "-"), // kind prefixes keep the three disjoint (a user may be named "-")
  setToken(next: string | null, who: string | null = null) {
    if (!(expired && who != null && who === owner)) {
      epoch += 1; // a different or unknown account never inherits unsent input
      clearScope(auth.scope()); // computed before owner/token change: the identity being left
    }
    owner = who;
    token = next?.trim() || null;
    signInNeeded = false;
    expired = false;
    accepted = false;
    try {
      if (token) sessionStorage.setItem(TOKEN_KEY, token);
      else sessionStorage.removeItem(TOKEN_KEY);
      if (owner) sessionStorage.setItem(OWNER_KEY, owner);
      else sessionStorage.removeItem(OWNER_KEY);
    } catch {
      // not persisted; still used for this page
    }
    notify();
  },
  /** Revoke a session token server-side; best effort, a failure leaves it to expire. */
  async revoke(value: string) {
    await fetch(`${BASE}/auth/logout`, { method: "POST", headers: { authorization: `Bearer ${value}` } }).catch(() => null);
  },
  /** Forget the token locally first (sign-out never waits on the network), then revoke it server-side. */
  async signOut() {
    const old = token;
    auth.setToken(null);
    signInNeeded = true;
    notify();
    if (old) await auth.revoke(old);
  },
};

/** Fetch an API URL with the bearer header; a 401 asks the shell to show the sign-in screen. */
export async function authFetch(url: string, init?: RequestInit): Promise<Response> {
  const headers = new Headers(init?.headers);
  if (token) headers.set("authorization", `Bearer ${token}`);
  const sent = epoch; // a reply to an earlier session must not change this one's auth state
  const sentWith = token; // same-user re-login keeps the epoch, so the token tells the old session apart
  let res: Response;
  try {
    res = await fetch(url, { ...init, headers });
  } catch {
    throw new ApiError(0, "network", "The server is not reachable.");
  }
  if (sent !== epoch || sentWith !== token) return res;
  if (res.ok && token) accepted = true;
  if (res.status === 401 && !signInNeeded) {
    signInNeeded = true;
    expired = token != null && accepted;
    notify();
  }
  return res;
}

async function fail(res: Response): Promise<never> {
  const body = await res.json().catch(() => null);
  const err = body?.error ?? {};
  throw new ApiError(res.status, err.code ?? `http_${res.status}`, err.message ?? res.statusText, err);
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await authFetch(BASE + path, init);
  if (!res.ok) return fail(res);
  return (await res.json().catch(() => null)) as T;
}

/** Downloads go through fetch so they carry the bearer header (a plain link or form cannot). */
export async function download(path: string, init?: RequestInit, openInTab = false): Promise<void> {
  const res = await authFetch(BASE + path, init);
  if (!res.ok) return fail(res);
  const url = URL.createObjectURL(await res.blob());
  if (openInTab) window.open(url, "_blank", "noopener");
  else {
    const name = /filename="?([^";]+)"?/.exec(res.headers.get("content-disposition") ?? "")?.[1] ?? "";
    const a = Object.assign(document.createElement("a"), { href: url, download: name });
    a.click();
  }
  setTimeout(() => URL.revokeObjectURL(url), 60_000); // the new tab or save dialog needs it a moment longer
}

export const postJson = <T>(path: string, data: unknown) =>
  api<T>(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(data) });

export const putJson = <T>(path: string, data: unknown) =>
  api<T>(path, { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify(data) });

export const postForm = <T>(path: string, form: FormData) => api<T>(path, { method: "POST", body: form });

export const del = (path: string) => api<null>(path, { method: "DELETE" });

// P24 calculation register (C1); calculations never touch the gate, score or findings
export type Calculation = S["CalculationOut"];
export type CalculationIn = S["CalculationIn"];
export type CalculationPatch = S["CalculationPatch"];
export type CalculationResult = S["CalculationResult"];
export type Discipline = CalculationIn["discipline"];
export type CalcStatus = Calculation["status"];
export type ProjectPage = S["PageOut"];
export type ProjectPageIn = S["PageIn"];
export type ProjectPagePatch = S["PagePatch"];

// P24 plane frame aid (C3)
export type FrameFormIn = S["FrameFormIn"];
export type FrameIfcIn = S["FrameIfcIn"];
export type FrameResult = S["FrameResult"];
export type StructuralAnalysis = S["Analysis"];

// P24 IFC inspector (D1–D3): read on demand from the stored file
export type Inspection = S["StructuralInspection"]; // T4: the inspection plus linked analysis members
export type PropertySet = S["PropertySet"];
export type EntityRef = S["EntityRef"];
export type EntityData = S["EntityData"];
export type IfcSystem = S["System"];
export type Borehole = S["Borehole"];
