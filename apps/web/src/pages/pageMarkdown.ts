// Markdown for project pages (P24/T9). Like copilot/markdown.ts it only parses text into plain data; the page
// renders that data as React elements, so no HTML in a page body ever reaches the DOM as markup.
import { inline, type Span } from "../copilot/markdown.ts";

export type PageBlock =
  | { kind: "h"; level: 1 | 2 | 3; text: string }
  | { kind: "p"; lines: string[] }
  | { kind: "callout"; lines: string[] }
  | { kind: "ul"; items: string[] }
  | { kind: "ol"; items: string[] }
  | { kind: "check"; items: { done: boolean; text: string }[] }
  | { kind: "table"; rows: string[][] }
  | { kind: "hr" };

export type MentionKind = "finding" | "element" | "clash" | "calc";
export type Piece = Span | { kind: "mention"; type: MentionKind; id: string };

const H = /^(#{1,3})\s+(.*)$/;
const CHECK = /^\s*[-*]\s+\[([ xX])\]\s?(.*)$/;
const UL = /^\s*[-*]\s+(.*)$/;
const OL = /^\s*\d+[.)]\s+(.*)$/;
const HR = /^\s*(?:-{3,}|\*{3,})\s*$/;
const QUOTE = /^>\s?(.*)$/;
const ROW = /^\s*\|(.*)\|\s*$/;
const SEPARATOR = /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/;

const cells = (row: string) => row.split("|").map((c) => c.trim());

export function pageBlocks(text: string): PageBlock[] {
  const out: PageBlock[] = [];
  let prev: PageBlock | undefined; // the block the next line may extend; a blank line clears it
  const extend = <K extends PageBlock["kind"]>(kind: K, push: (b: Extract<PageBlock, { kind: K }>) => void, make: () => PageBlock) => {
    if (prev?.kind === kind) push(prev as Extract<PageBlock, { kind: K }>);
    else out.push((prev = make()));
  };
  for (const raw of text.split("\n")) {
    const line = raw.trimEnd();
    let m: RegExpMatchArray | null;
    if (!line.trim()) prev = undefined;
    else if ((m = line.match(H))) out.push((prev = { kind: "h", level: m[1].length as 1 | 2 | 3, text: m[2] }));
    else if (HR.test(line)) out.push((prev = { kind: "hr" }));
    else if ((m = line.match(CHECK))) {
      const item = { done: m[1] !== " ", text: m[2] };
      extend("check", (b) => b.items.push(item), () => ({ kind: "check", items: [item] }));
    } else if ((m = line.match(UL))) {
      const item = m[1];
      extend("ul", (b) => b.items.push(item), () => ({ kind: "ul", items: [item] }));
    } else if ((m = line.match(OL))) {
      const item = m[1];
      extend("ol", (b) => b.items.push(item), () => ({ kind: "ol", items: [item] }));
    } else if ((m = line.match(QUOTE))) {
      const item = m[1];
      extend("callout", (b) => b.lines.push(item), () => ({ kind: "callout", lines: [item] }));
    } else if ((m = line.match(ROW))) {
      if (prev?.kind === "table" && prev.rows.length === 1 && SEPARATOR.test(line)) continue;
      const row = cells(m[1]);
      extend("table", (b) => b.rows.push(row), () => ({ kind: "table", rows: [row] }));
    } else extend("p", (b) => b.lines.push(line), () => ({ kind: "p", lines: [line] }));
  }
  return out;
}

// GlobalIds use [0-9A-Za-z_$]; finding ids are keys like "abc-123"; the id never carries markup characters.
const MENTION = /@(finding|element|clash|calc):([A-Za-z0-9_$.-]+)/g;

export function pieces(text: string): Piece[] {
  const out: Piece[] = [];
  let last = 0;
  for (const m of text.matchAll(MENTION)) {
    if (m.index > last) out.push(...inline(text.slice(last, m.index)));
    out.push({ kind: "mention", type: m[1] as MentionKind, id: m[2] });
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(...inline(text.slice(last)));
  return out;
}

/** Where a mention opens; null when it needs a revision and none is open. */
export function mentionHref(type: MentionKind, id: string, ctx: { projectId: number; revisionId?: number }): string | null {
  const ref = encodeURIComponent(id);
  if (type === "calc") return `/projects/${ctx.projectId}/calculations?calc=${ref}`;
  if (type === "clash") return `/projects/${ctx.projectId}`; // the coordination panel lives on the overview
  if (ctx.revisionId == null) return null;
  return type === "element" ? `/revisions/${ctx.revisionId}/explorer?focus=${ref}` : `/revisions/${ctx.revisionId}/quality?finding=${ref}`;
}

export const SLASH_COMMANDS = [
  { id: "heading", label: "Heading", snippet: "## " },
  { id: "list", label: "List", snippet: "- " },
  { id: "checklist", label: "Checklist", snippet: "- [ ] " },
  { id: "table", label: "Table", snippet: "| Column | Column |\n| --- | --- |\n|  |  |" },
  { id: "divider", label: "Divider", snippet: "---\n" },
  { id: "callout", label: "Callout", snippet: "> " },
] as const;
export type SlashCommand = (typeof SLASH_COMMANDS)[number];

/** The `/word` typed at the start of the caret's line, or null when no slash command is being typed. */
export function slashQuery(text: string, caret: number): string | null {
  const start = text.lastIndexOf("\n", caret - 1) + 1;
  return /^\/([a-z]*)$/i.exec(text.slice(start, caret))?.[1].toLowerCase() ?? null;
}

export const matchingCommands = (query: string) => SLASH_COMMANDS.filter((c) => c.id.startsWith(query));

/** Replace the `/word` before the caret with the command's Markdown; returns the new text and caret. */
export function applySlash(text: string, caret: number, command: SlashCommand): { text: string; caret: number } {
  const start = text.lastIndexOf("\n", caret - 1) + 1;
  const next = text.slice(0, start) + command.snippet + text.slice(caret);
  return { text: next, caret: start + command.snippet.length };
}
