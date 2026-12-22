import type { ApiError, Role } from "../api/client";
import type { T } from "../i18n";

export const ROLES: Role[] = ["viewer", "editor", "owner"];

export const roleLabel = (role: Role, t: T) => ({ viewer: t("Viewer"), editor: t("Editor"), owner: t("Owner") })[role];

// type-only import keeps this module runnable under `node --test` (no extensionless runtime imports)
const isApi = (e: unknown): e is ApiError => e instanceof Error && typeof (e as ApiError).status === "number";
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** Sign-in failures: one sentence for wrong credentials (never which half was wrong), one for the throttle. */
export function loginError(e: unknown, t: T): string {
  if (isApi(e) && e.status === 401) return t("Wrong name or password.");
  if (isApi(e) && e.code === "network") return t("The server is not reachable. Tell your administrator.");
  if (isApi(e) && e.status === 429) return t("Too many sign-in attempts. Wait a minute and try again.");
  return message(e);
}

/** Invite acceptance: unknown, used and expired codes share one 404 by design (contract). */
export function acceptError(e: unknown, t: T): string {
  if (!(isApi(e))) return message(e);
  if (e.status === 404) return t("This invite link is not valid. It may have been used, revoked, or expired.");
  if (e.status === 409) return t("That name is already taken. Choose another, or sign in first and join as yourself.");
  if (e.status === 422) return e.message || t("The password does not meet the policy.");
  return e.message;
}

/** 409 last_owner gets its own sentence; everything else shows the server message. */
export function memberError(e: unknown, t: T): string {
  if (isApi(e) && e.code === "last_owner") return t("A project needs at least one owner. Make someone else an owner first.");
  if (isApi(e) && e.status === 403) return t("Your role in this project does not allow this.");
  return message(e);
}

export const inviteLink = (code: string, origin: string) => `${origin}/invite/${encodeURIComponent(code)}`;
