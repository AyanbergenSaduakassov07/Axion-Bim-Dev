import { useQueryClient } from "@tanstack/react-query";
import { useState, useSyncExternalStore, type FormEvent } from "react";
import { auth, postJson, type Session } from "../api/client";
import { useT } from "../i18n";
import { loginError } from "./team";
import { btn, btnPrimary, input } from "../ui";

/** Shown when the API answers 401: the server runs with AXIOM_AUTH on and this tab has no valid session. */
export function SignIn() {
  const { t } = useT();
  const qc = useQueryClient();
  const expired = useSyncExternalStore(auth.subscribe, auth.expired);
  const [useToken, setUseToken] = useState(() => auth.token() != null && !auth.expired());
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  // A rejected token unmounts this form while it is tried, so restore it from auth (masked input).
  const [tokenValue, setTokenValue] = useState(() => (auth.expired() ? "" : (auth.token() ?? "")));
  const token = useSyncExternalStore(auth.subscribe, auth.token);
  const rejected = token != null && !expired; // a token is set but the server answered 401 before accepting it
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const signInWithPassword = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const s = await postJson<Session>("/auth/login", { name: name.trim(), password });
      qc.clear(); // nothing cached from another account survives
      auth.setToken(s.token, name.trim());
    } catch (err) {
      setError(loginError(err, t));
    } finally {
      setBusy(false);
    }
  };
  const signInWithToken = (e: FormEvent) => {
    e.preventDefault();
    qc.clear();
    auth.setToken(tokenValue);
    qc.invalidateQueries();
  };

  return (
    <div className="mx-auto mt-16 max-w-md space-y-3 text-sm">
      <h1 className="text-[24px] leading-tight font-semibold tracking-tight">{t("Sign in")}</h1>
      {expired && <p role="status" className="text-sev-medium">{t("Your session has ended. Sign in again.")}</p>}
      {useToken ? (
        <form onSubmit={signInWithToken} className="space-y-3">
          <p className="text-muted">{t("Scripts and CLI users can paste a personal API token. Create one under Account, or ask the project owner to run `axiom user token NAME`.")}</p>
          <label className="block space-y-1">
            <span>{t("Access token")}</span>
            <input className={`${input} w-full`} type="password" autoComplete="off" value={tokenValue} onChange={(e) => setTokenValue(e.target.value)} placeholder="axm_…" required />
          </label>
          {rejected && <p role="alert" className="text-sev-high">{t("The token was not accepted. Check it and try again.")}</p>}
          <div className="flex gap-2">
            <button className={btnPrimary} type="submit">
              {t("Sign in")}
            </button>
            <button className={btn} type="button" onClick={() => setUseToken(false)}>
              {t("Use name and password")}
            </button>
          </div>
        </form>
      ) : (
        <form onSubmit={signInWithPassword} className="space-y-3">
          <label className="block space-y-1">
            <span>{t("Name")}</span>
            <input className={`${input} w-full`} autoComplete="username" value={name} onChange={(e) => setName(e.target.value)} required />
          </label>
          <label className="block space-y-1">
            <span>{t("Password")}</span>
            <input className={`${input} w-full`} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </label>
          {error && <p role="alert" className="text-sev-high">{error}</p>}
          <div className="flex gap-2">
            <button className={btnPrimary} type="submit" disabled={busy}>
              {t("Sign in")}
            </button>
            <button className={btn} type="button" onClick={() => setUseToken(true)}>
              {t("Use an API token")}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
