import type { Role } from "./api/client";

/** What a project role may do, mirroring the server's REQUIRED table (axiom/auth.py). Unknown role: nothing. */
export const canDo = (role: Role | undefined) => ({
  write: role === "editor" || role === "owner",
  approve: role === "owner", // certificates, gate policy, delivery stage, approving and applying edits
});
