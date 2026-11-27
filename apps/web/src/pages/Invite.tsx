import { useQueryClient } from "@tanstack/react-query";
import { useState, useSyncExternalStore, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router";
import { api, auth, postJson, type InviteAccepted } from "../api/client";
import { useInvite, useMe } from "../api/queries";
import { useT } from "../i18n";
import { btnPrimary, date, input, Panel, Q } from "../ui";
import { acceptError, roleLabel } from "./team";

/** /invite/:code — reachable without a session; a new user creates an account, a signed-in user joins as themselves. */
export function Invite() {
  const code = useParams().code ?? "";
  const { t } = useT();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const token = useSyncExternalStore(auth.subscribe, auth.token);
  const invite = useInvite(code);
  const me = useMe(token != null);
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const path = `/invites/${encodeURIComponent(code)}/accept`;

  const finish = (r: InviteAccepted) => {
    qc.clear();
    auth.setToken(r.token);
    navigate(`/projects/${r.project_id}`);
  };
  const run = async (call: () => Promise<InviteAccepted>) => {
    setBusy(true);
    setError(null);
    try {
      finish(await call());
    } catch (err) {
      setError(acceptError(err, t));
    } finally {
      setBusy(false);
    }
  };
  const createAccount = (e: FormEvent) => {
    e.preventDefault();
    if (password !== confirm) return setError(t("The passwords do not match."));
    void run(() => postJson<InviteAccepted>(path, { name: name.trim(), password }));
  };
  const joinAsMe = () => void run(() => api<InviteAccepted>(path, { method: "POST" }));
  const signedIn = me.data?.auth === "on" && me.data.id != null;

  return (
    <div className="mx-auto mt-10 max-w-md space-y-4 text-sm">
      <h1 className="text-base font-semibold">{t("Project invite")}</h1>
      <Panel>
        <Q q={invite}>
          {(inv) => (
            <div className="space-y-3">
              <p>
                {t("You are invited to {project} as {role}.", { project: inv.project_name, role: roleLabel(inv.role, t) })}
              </p>
              <p className="text-xs text-muted">{t("The link expires {date}.", { date: date(inv.expires_at) })}</p>
              {signedIn ? (
                <button className={btnPrimary} onClick={joinAsMe} disabled={busy}>
                  {t("Join as {name}", { name: me.data!.name })}
                </button>
              ) : (
                <form onSubmit={createAccount} aria-label={t("Create account")} className="space-y-3">
                  <label className="block space-y-1">
                    <span>{t("Name")}</span>
                    <input className={`${input} w-full`} autoComplete="username" value={name} onChange={(e) => setName(e.target.value)} required />
                  </label>
                  <label className="block space-y-1">
                    <span>{t("Password")}</span>
                    <input className={`${input} w-full`} type="password" autoComplete="new-password" minLength={12} maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)} required />
                  </label>
                  <label className="block space-y-1">
                    <span>{t("Confirm password")}</span>
                    <input className={`${input} w-full`} type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required />
                  </label>
                  <p className="text-xs text-muted">{t("At least 12 characters, and not your name.")}</p>
                  <button className={btnPrimary} type="submit" disabled={busy}>
                    {t("Create account and join")}
                  </button>
                </form>
              )}
              {error && <p role="alert" className="text-sev-high">{error}</p>}
            </div>
          )}
        </Q>
      </Panel>
    </div>
  );
}
