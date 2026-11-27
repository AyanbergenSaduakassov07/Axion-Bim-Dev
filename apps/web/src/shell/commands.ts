import type { Workspace } from "./workspace";

export type CommandResult = { go: string } | { say: string } | { help: true };

const REVISION_VIEWS: Record<string, string> = {
  quality: "quality", q: "quality", audit: "quality",
  "3d": "explorer", model: "explorer", view: "explorer",
  qto: "quantities", quantities: "quantities", boq: "quantities",
  query: "query", find: "query",
};

/** AutoCAD-style command line: a known word navigates, anything else is a question for the project copilot. */
export function resolveCommand(raw: string, ws: Workspace): CommandResult | null {
  const text = raw.trim();
  if (!text) return null;
  const word = text.toLowerCase();
  if (word === "help" || word === "?") return { help: true };
  if (word === "projects" || word === "home") return { go: "/" };
  if (word === "account") return { go: "/account" };
  const view = REVISION_VIEWS[word];
  if (view) return ws.revisionId ? { go: `/revisions/${ws.revisionId}/${view}` } : { say: "Open a revision first." };
  if (word === "revisions" || word === "rev") return ws.modelId ? { go: `/models/${ws.modelId}/revisions` } : { say: "Open a model first." };
  if (word === "upload") return ws.modelId ? { go: `/models/${ws.modelId}/upload` } : { say: "Open a model first." };
  if (word === "members" || word === "team") return ws.projectId ? { go: `/projects/${ws.projectId}/members` } : { say: "Open a project first." };
  if (word === "copilot" || word === "ask") return ws.projectId ? { go: `/projects/${ws.projectId}/copilot` } : { say: "Open a project first." };
  if (!ws.projectId) return { say: "Open a project first." };
  return { go: `/projects/${ws.projectId}/copilot?q=${encodeURIComponent(text)}` };
}

/** Shown by `help`: command words and the translated page each opens. */
export const COMMAND_HELP = [
  ["quality, q", "Quality"],
  ["3d, model", "3D model"],
  ["qto, quantities", "Quantities"],
  ["query", "Query"],
  ["revisions", "Revisions"],
  ["upload", "Upload revision"],
  ["members", "Members"],
  ["copilot", "Copilot"],
  ["projects", "Projects"],
] as const;
