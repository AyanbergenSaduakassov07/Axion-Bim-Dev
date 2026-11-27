import { useState, type FormEvent } from "react";
import { ApiError, putJson, type PersonalToken, type PersonalTokenCreated } from "../api/client";
import { useMe, useMyTokens, useTokenActions } from "../api/queries";
import { useT, type T } from "../i18n";
import { btn, btnPrimary, date, Empty, input, Panel, Q, row, table, thead } from "../ui";

function passwordError(e: unknown, t: T): string {
  if (e instanceof ApiError && e.status === 401) return t("The current password is wrong.");
  if (e instanceof ApiError && e.status === 429) return t("Too many attempts. Wait a minute and try again.");
  return e instanceof Error ? e.message : String(e);
}

function PasswordForm() {
  const { t } = useT();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (next !== confirm) return setMsg({ ok: false, text: t("The passwords do not match.") });
    setBusy(true);
    try {
      await putJson("/me/password", { current, new: next });
      setCurrent("");
      setNext("");
      setConfirm("");
      setMsg({ ok: true, text: t("Password changed. Your other sessions were signed out.") });
    } catch (err) {
      setMsg({ ok: false, text: passwordError(err, t) });
    } finally {
      setBusy(false);
    }
  };
  return (
    <Panel title={t("Change password")}>
      <form onSubmit={submit} className="max-w-sm space-y-3 text-sm">
        <label className="block space-y-1 text-xs text-muted">
          <span>{t("Current password")}</span>
          <input className={`${input} w-full text-fg`} type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required />
        </label>
        <label className="block space-y-1 text-xs text-muted">
          <span>{t("New password")}</span>
          <input className={`${input} w-full text-fg`} type="password" autoComplete="new-password" minLength={12} maxLength={128} value={next} onChange={(e) => setNext(e.target.value)} required />
        </label>
        <label className="block space-y-1 text-xs text-muted">
          <span>{t("Confirm new password")}</span>
          <input className={`${input} w-full text-fg`} type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required />
        </label>
        <p className="text-xs text-muted">{t("At least 12 characters, and not your name.")}</p>
        {msg && (
          <p role={msg.ok ? "status" : "alert"} className={msg.ok ? "text-ok" : "text-sev-high"}>
            {msg.text}
          </p>
        )}
        <button className={btnPrimary} type="submit" disabled={busy}>
          {t("Change password")}
        </button>
      </form>
    </Panel>
  );
}

function Tokens() {
  const { t } = useT();
  const tokens = useMyTokens();
  const { create, revoke } = useTokenActions();
  const [label, setLabel] = useState("");
  const [days, setDays] = useState("90");
  const [created, setCreated] = useState<PersonalTokenCreated | null>(null);
  const [copied, setCopied] = useState(false);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setCopied(false);
    create.mutate({ label: label.trim(), days: days ? Number(days) : null }, { onSuccess: (r) => (setCreated(r), setLabel("")) });
  };
  const copy = async () => {
    if (!created) return;
    try {
      await navigator.clipboard.writeText(created.token);
      setCopied(true);
    } catch {
      setCopied(false); // clipboard blocked: the token stays selectable in the field
    }
  };
  const err = create.error ?? revoke.error;
  return (
    <Panel title={t("Personal API tokens")}>
      <p className="mb-3 text-sm text-muted">{t("Tokens let scripts and the CLI act as you. They keep working after a password change; revoke one you no longer use.")}</p>
      <form onSubmit={submit} className="mb-3 flex flex-wrap items-end gap-2 text-sm" aria-label={t("New token")}>
        <label className="space-y-1 text-xs text-muted">
          <span className="block">{t("Label")}</span>
          <input className={`${input} text-fg`} value={label} onChange={(e) => setLabel(e.target.value)} placeholder={t("e.g. CI export")} required />
        </label>
        <label className="space-y-1 text-xs text-muted">
          <span className="block">{t("Expires after")}</span>
          <select className={`${input} font-mono tabular-nums text-fg`} value={days} onChange={(e) => setDays(e.target.value)}>
            <option value="30">{t("{n} days", { n: 30 })}</option>
            <option value="90">{t("{n} days", { n: 90 })}</option>
            <option value="365">{t("{n} days", { n: 365 })}</option>
            <option value="">{t("Never")}</option>
          </select>
        </label>
        <button className={btnPrimary} type="submit" disabled={create.isPending}>
          {t("Create token")}
        </button>
      </form>
      {created && (
        <div className="mb-3 space-y-1 rounded-md border border-line bg-raised p-2 text-sm">
          <p>{t("Copy this token now. It is shown only once.")}</p>
          <div className="flex gap-2">
            <input className={`${input} min-w-0 flex-1 font-mono`} readOnly value={created.token} aria-label={t("New token value")} onFocus={(e) => e.target.select()} />
            <button className={btn} onClick={copy}>
              {copied ? t("Copied") : t("Copy")}
            </button>
          </div>
        </div>
      )}
      {err && <p role="alert" className="mb-2 text-sm text-sev-high">{err.message}</p>}
      <Q q={tokens} empty={(d) => d.length === 0 && t("No tokens.")}>
        {(rows: PersonalToken[]) => (
          <table className={`${table} [&_td]:px-2 [&_th]:px-2`}>
            <thead className={thead}>
              <tr>
                <th className="py-1 pr-3 font-medium">{t("Label")}</th>
                <th className="py-1 pr-3 font-medium">{t("Kind")}</th>
                <th className="py-1 pr-3 font-medium">{t("Created")}</th>
                <th className="py-1 pr-3 font-medium">{t("Last used")}</th>
                <th className="py-1 pr-3 font-medium">{t("Expires")}</th>
                <th className="py-1 font-medium"><span className="sr-only">{t("Actions")}</span></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className={row}>
                  <td className="py-1.5 pr-3">{r.label ?? "—"}</td>
                  <td className="py-1.5 pr-3 text-muted">{r.kind === "session" ? t("Sign-in session") : t("API token")}</td>
                  <td className="py-1.5 font-mono text-xs tabular-nums text-muted">{date(r.created_at)}</td>
                  <td className="py-1.5 font-mono text-xs tabular-nums text-muted">{r.last_used_at ? date(r.last_used_at) : "—"}</td>
                  <td className="py-1.5 font-mono text-xs tabular-nums text-muted">{r.expires_at ? date(r.expires_at) : t("Never")}</td>
                  <td className="py-1.5">
                    <button className={btn} disabled={revoke.isPending} onClick={() => revoke.mutate(r.id)}>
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

/** /account — password and personal tokens; on an auth-off server there is no account to manage. */
export function Account() {
  const { t } = useT();
  const me = useMe();
  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <h1 className="text-base font-semibold">{t("Account")}</h1>
      <Q q={me}>
        {(m) =>
          m.auth === "off" ? (
            <Empty>{t("This server runs without sign-in, so there is no account to manage.")}</Empty>
          ) : (
            <>
              <p className="text-sm text-muted">{t("Signed in as {name}.", { name: m.name })}</p>
              <PasswordForm />
              <Tokens />
            </>
          )
        }
      </Q>
    </div>
  );
}
