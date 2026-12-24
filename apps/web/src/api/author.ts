import { auth } from "./client.ts";

const authorKey = () => `axiom.author.${auth.scope()}`;
/** Name sent with issue changes and shown in their history. Typed by the user, not verified (no login yet). */
export function authorName(): string {
  try {
    return localStorage.getItem(authorKey()) ?? "";
  } catch {
    return "";
  }
}
export const AUTHOR_EVENT = "axiom:author";
export function setAuthorName(name: string): void {
  try {
    localStorage.setItem(authorKey(), name);
  } catch {
    // private window: the name is simply not remembered
  }
  window.dispatchEvent(new Event(AUTHOR_EVENT));
}
/** Blur of an author input: write only what the user changed, so an untouched input never overwrites a newer name. */
export function saveAuthorIfEdited(typed: string, shown: string): void {
  const next = typed.trim();
  if (next !== shown.trim()) setAuthorName(next);
}
