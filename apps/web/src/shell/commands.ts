/** AutoCAD-style typed commands for the workspace command line. Pure: no React, no DOM. */
export type CommandId =
  | "fit" | "section" | "measure" | "isolate" | "unisolate" | "hide" | "show"
  | "explorer" | "clash" | "quality" | "query" | "qto" | "rev";

export type Command = {
  id: CommandId;
  /** First alias is the canonical name shown in the list. */
  aliases: string[];
  label: string;
  /** "viewer" runs on the open 3D view; the others navigate and need that context in the URL. */
  needs: "viewer" | "revision" | "project" | "model";
};

export const COMMANDS: Command[] = [
  { id: "fit", aliases: ["FIT", "ZE", "Z E", "ZOOM E", "ZOOM EXTENTS"], label: "Fit the model in view", needs: "viewer" },
  { id: "section", aliases: ["SECTION", "SEC"], label: "Cut at a height in percent (SECTION 40), SECTION OFF clears", needs: "viewer" },
  { id: "measure", aliases: ["MEASURE", "DIST", "DI"], label: "Distance between two picked points", needs: "viewer" },
  { id: "isolate", aliases: ["ISOLATE", "ISO"], label: "Show only the selected element", needs: "viewer" },
  { id: "unisolate", aliases: ["UNISOLATE", "UNISO"], label: "Show every element again", needs: "viewer" },
  { id: "hide", aliases: ["HIDE"], label: "Hide an IFC class (HIDE IfcSlab)", needs: "viewer" },
  { id: "show", aliases: ["SHOW", "UNHIDE"], label: "Show a hidden IFC class (SHOW IfcSlab)", needs: "viewer" },
  { id: "explorer", aliases: ["3D", "EXPLORER"], label: "Open the 3D model", needs: "revision" },
  { id: "clash", aliases: ["CLASH"], label: "Clash and coordination", needs: "project" },
  { id: "quality", aliases: ["QUALITY", "Q"], label: "Quality Center", needs: "revision" },
  { id: "query", aliases: ["QUERY"], label: "Query the model", needs: "revision" },
  { id: "qto", aliases: ["QTO", "QUANTITIES"], label: "Quantity takeoff", needs: "revision" },
  { id: "rev", aliases: ["REV", "REVISIONS"], label: "Revision timeline", needs: "model" },
];

export type Parsed = { command: Command; arg: string };

/** Longest alias wins, so "Z E" beats nothing and "UNISO" never reads as "UNISOLATE" + junk. Case and spacing are free. */
export function parseCommand(text: string): Parsed | null {
  const typed = text.trim().replace(/\s+/g, " ");
  const upper = typed.toUpperCase();
  let best: Parsed | null = null;
  let bestLen = -1;
  for (const command of COMMANDS) {
    for (const alias of command.aliases) {
      const fits = upper === alias || upper.startsWith(`${alias} `);
      if (fits && alias.length > bestLen) {
        best = { command, arg: typed.slice(alias.length).trim() };
        bestLen = alias.length;
      }
    }
  }
  return best;
}

/** Commands whose name or alias starts with what is typed so far (the palette list). */
export function suggest(text: string): Command[] {
  const upper = text.trim().toUpperCase();
  return upper ? COMMANDS.filter((c) => c.aliases.some((a) => a.startsWith(upper))) : COMMANDS;
}

export type RouteContext = { revisionId?: number; projectId?: number; modelId?: number };

export function routeContext(pathname: string): RouteContext {
  const num = (re: RegExp) => {
    const m = re.exec(pathname);
    return m ? Number(m[1]) : undefined;
  };
  return { revisionId: num(/^\/revisions\/(\d+)/), projectId: num(/^\/projects\/(\d+)/), modelId: num(/^\/models\/(\d+)/) };
}

/**
 * Keep the open revision like an open drawing: pages without ids (projects list, account) and pages of the
 * same model or project keep the last revision; another model or project drops what no longer belongs.
 */
export function carryContext(last: RouteContext, now: RouteContext): RouteContext {
  if (now.revisionId) return now;
  if (now.modelId) return now.modelId === last.modelId ? last : { modelId: now.modelId };
  if (now.projectId) return now.projectId === last.projectId ? { projectId: last.projectId, modelId: last.modelId, revisionId: last.revisionId } : { projectId: now.projectId };
  return last;
}

/** Where a navigation command goes, or null when the URL lacks the project/model/revision it needs. */
export function commandPath(id: CommandId, ctx: RouteContext): string | null {
  const { revisionId: r, projectId: p, modelId: m } = ctx;
  switch (id) {
    case "explorer": return r ? `/revisions/${r}/explorer` : null;
    case "quality": return r ? `/revisions/${r}/quality` : null;
    case "query": return r ? `/revisions/${r}/query` : null;
    case "qto": return r ? `/revisions/${r}/quantities` : null;
    case "clash": return p ? `/projects/${p}` : null;
    case "rev": return m ? `/models/${m}/revisions` : null;
    default: return null;
  }
}

/** SECTION argument: OFF clears, a number 1–99 cuts at that percent of the height, empty means half. */
export function sectionCut(arg: string): number | "off" | null {
  if (!arg) return 50;
  if (/^off$/i.test(arg)) return "off";
  const n = Number(arg.replace("%", ""));
  return Number.isFinite(n) && n > 0 && n < 100 ? n : null;
}
