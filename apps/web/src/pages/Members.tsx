import { useState } from "react";
import { Link, useParams } from "react-router";
import type { InviteCreated, Member, ProjectAuditRow, Role } from "../api/client";
import { useInvites, useMe, useMemberActions, useMembers, useProjectAuditLog, useProjects } from "../api/queries";
import { useT } from "../i18n";
import { inviteLink, memberError, ROLES, roleLabel } from "./team";
import { btn, btnPrimary, date, Empty, input, num, Panel, Q, row, table, thead } from "../ui";

const th = "px-2 py-1.5 font-medium";
const td = "px-2 py-1.5";
const timestamp = `${td} whitespace-nowrap font-mono text-xs tabular-nums text-muted`;

function MembersTable({ projectId, isOwner, meId }: { projectId: number; isOwner: boolean; meId: number | null }) {
  const { t } = useT();
  const members = useMembers(projectId);
  const { setRole, remove } = useMemberActions(projectId);
  const error = setRole.error ?? remove.error;
  return (
    <Panel title={t("Members")}>
      <Q q={members} empty={(d) => d.length === 0 && t("No members yet.")}>
        {(rows: Member[]) => (
          <table className={table}>
            <thead className={thead}>
              <tr>
                <th className={th}>{t("Name")}</th>
                <th className={th}>{t("Role")}</th>
                <th className={th}>{t("Added")}</th>
                {isOwner && <th className={th}><span className="sr-only">{t("Actions")}</span></th>}
              </tr>
            </thead>
            <tbody>
              {rows.map((m) => (
                <tr key={m.user_id} className={row}>
                  <td className={td}>
                    {m.name} {m.user_id === meId && <span className="text-xs text-muted">({t("you")})</span>}
                  </td>
                  <td className={td}>
                    {isOwner ? (
                      <select
                        className={input}
                        aria-label={t("Role of {name}", { name: m.name })}
                        value={m.role}
                        disabled={setRole.isPending}
                        onChange={(e) => setRole.mutate({ userId: m.user_id, role: e.target.value as Role })}
                      >
                        {ROLES.map((r) => (
                          <option key={r} value={r}>
                            {roleLabel(r, t)}
                          </option>
                        ))}
                      </select>
                    ) : (
                      roleLabel(m.role, t)
                    )}
                  </td>
                  <td className={timestamp}>{date(m.created_at)}</td>
                  {isOwner && (
                    <td className={td}>
                      <button className={btn} disabled={remove.isPending} onClick={() => remove.mutate(m.user_id)} aria-label={t("Remove {name}", { name: m.name })}>
                        {t("Remove")}
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Q>
      {error && <p role="alert" className="mt-2 text-sm text-sev-high">{memberError(error, t)}</p>}
    </Panel>
  );
}

function Invites({ projectId }: { projectId: number }) {
  const { t } = useT();
  const invites = useInvites(projectId, true);
  const { invite, revokeInvite } = useMemberActions(projectId);
  const [role, setRole] = useState<Role>("viewer");
  const [created, setCreated] = useState<InviteCreated | null>(null);
  const [copied, setCopied] = useState(false);
  const link = created ? inviteLink(created.code, window.location.origin) : "";
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
    } catch {
      setCopied(false); // clipboard blocked: the link stays selectable in the field
    }
  };
  return (
    <Panel
      title={t("Invites")}
      actions={
        <form
          className="flex flex-wrap items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            setCopied(false);
            invite.mutate(role, { onSuccess: setCreated });
          }}
        >
          <select className={input} aria-label={t("Invite role")} value={role} onChange={(e) => setRole(e.target.value as Role)}>
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {roleLabel(r, t)}
              </option>
            ))}
          </select>
          <button className={btnPrimary} type="submit" disabled={invite.isPending}>
            {t("Create invite link")}
          </button>
        </form>
      }
    >
      {created && (
        <div className="mb-3 space-y-1 rounded-md border border-line bg-raised p-2 text-sm">
          <p>{t("Send this link to the person you invite. It works once and is shown only now.")}</p>
          <div className="flex gap-2">
            <input className={`${input} min-w-0 flex-1 font-mono text-muted`} readOnly value={link} aria-label={t("Invite link")} onFocus={(e) => e.target.select()} />
            <button className={btn} onClick={copy}>
              {copied ? t("Copied") : t("Copy")}
            </button>
          </div>
        </div>
      )}
      {invite.error && <p role="alert" className="mb-2 text-sm text-sev-high">{memberError(invite.error, t)}</p>}
      <Q q={invites} empty={(d) => d.length === 0 && t("No open invites.")}>
        {(rows) => (
          <table className={table}>
            <thead className={thead}>
              <tr>
                <th className={th}>{t("Role")}</th>
                <th className={th}>{t("Created")}</th>
                <th className={th}>{t("Expires")}</th>
                <th className={th}><span className="sr-only">{t("Actions")}</span></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((i) => (
                <tr key={i.id} className={row}>
                  <td className={td}>{roleLabel(i.role, t)}</td>
                  <td className={timestamp}>{date(i.created_at)}</td>
                  <td className={timestamp}>{date(i.expires_at)}</td>
                  <td className={td}>
                    <button className={btn} disabled={revokeInvite.isPending} onClick={() => revokeInvite.mutate(i.id)}>
                      {t("Revoke")}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Q>
    </Panel>
  );
}

function AuditLog({ projectId, names }: { projectId: number; names: Map<number, string> }) {
  const { t } = useT();
  const log = useProjectAuditLog(projectId, true);
  return (
    <Panel title={t("Audit log")}>
      <Q q={log} empty={(d) => d.length === 0 && t("No recorded actions yet.")}>
        {(rows: ProjectAuditRow[]) => (
          <div className="max-h-96 overflow-auto">
            <table className={table}>
              <thead className={thead}>
                <tr>
                  <th className={th}>{t("Time")}</th>
                  <th className={th}>{t("User")}</th>
                  <th className={th}>{t("Action")}</th>
                  <th className={th}>{t("Request")}</th>
                  <th className={`${th} ${num}`}>{t("Status")}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id} className={row}>
                    <td className={timestamp}>{date(r.at)}</td>
                    <td className={`${td} ${r.user_id != null && !names.has(r.user_id) ? "font-mono text-xs text-muted" : ""}`}>{r.user_id == null ? "—" : (names.get(r.user_id) ?? `#${r.user_id}`)}</td>
                    <td className={td}>{r.action ?? "—"}</td>
                    <td className={`${td} font-mono text-xs text-muted`}>
                      {r.method} {r.path}
                    </td>
                    <td className={`${td} ${num} ${r.status >= 400 ? "text-sev-high" : ""}`}>{r.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Q>
    </Panel>
  );
}

/** /projects/:projectId/members — everyone in the project reads the list; owners manage members, invites and the audit log. */
export function Members() {
  const projectId = Number(useParams().projectId);
  const { t } = useT();
  const project = useProjects().data?.find((p) => p.id === projectId);
  const me = useMe().data;
  const members = useMembers(projectId).data ?? [];
  const isOwner = project?.role === "owner";
  const names = new Map(members.map((m) => [m.user_id, m.name]));
  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <nav aria-label={t("Breadcrumb")} className="text-xs text-muted">
        <Link className="inline-flex min-h-8 items-center text-accent hover:underline" to={`/projects/${projectId}`}>
          {project?.name ?? t("Project {id}", { id: projectId })}
        </Link>
      </nav>
      <h1 className="text-base font-semibold">{t("Members")}</h1>
      {!isOwner && project && <Empty>{t("Only project owners can change members or create invites.")}</Empty>}
      <MembersTable projectId={projectId} isOwner={isOwner} meId={me?.id ?? null} />
      {isOwner && <Invites key={projectId} projectId={projectId} />}
      {isOwner && <AuditLog projectId={projectId} names={names} />}
    </div>
  );
}
