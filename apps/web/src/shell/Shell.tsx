import { useQueryClient } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { auth } from "../api/client";
import { LANGS, useT } from "../i18n";
import { SignIn } from "../pages/SignIn";
import { clearCache } from "../viewer/cache";
import { CommandLine } from "./CommandLine";
import { ProofCube } from "./Logo";
import { ProjectBrowser } from "./ProjectBrowser";
import { StatusBar } from "./StatusBar";
import { useWorkspace } from "./workspace";

const menu = ({ isActive }: { isActive?: boolean }) =>
  `rounded px-2 py-1 hover:bg-chrome-line hover:text-chrome-fg ${isActive ? "text-chrome-fg" : "text-chrome-muted"}`;

/** Workstation layout: title bar, Project Browser, drafting canvas, command line, status bar (docs/p21/ui-overhaul.md). */
export function Shell() {
  const { t, lang, setLang } = useT();
  const token = useSyncExternalStore(auth.subscribe, auth.token);
  const signInNeeded = useSyncExternalStore(auth.subscribe, auth.signInNeeded);
  const publicPage = useLocation().pathname.startsWith("/invite/"); // invite links work before signing in
  const workspace = !publicPage && !signInNeeded;
  const ws = useWorkspace();
  const qc = useQueryClient();
  const signOut = () => {
    const revoke = auth.signOut(); // forgets the token synchronously, then revokes it server-side
    void qc.cancelQueries();
    qc.clear(); // the back button must not show the previous account's cached data
    clearCache();
    return revoke;
  };
  return (
    <div className="flex h-dvh flex-col bg-chrome">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-panel focus:p-2">
        {t("Skip to content")}
      </a>
      <header className="flex h-11 shrink-0 items-center gap-3 border-b border-chrome-line bg-chrome px-3 text-sm text-chrome-fg">
        <Link to="/" className="flex items-center gap-2 pr-2">
          <ProofCube className="size-6 text-chrome-fg" />
          <span className="text-[17px] font-semibold tracking-tight">axiom</span>
          <span className="rounded border border-chrome-line px-1 font-mono text-[10px] tracking-[0.12em] text-chrome-muted">BIM</span>
        </Link>
        <span aria-hidden className="h-5 w-px bg-chrome-line" />
        <nav className="flex items-center gap-1 text-[13px]">
          <NavLink to="/" end className={menu}>
            {t("Projects")}
          </NavLink>
        </nav>
        <div className="ml-auto flex items-center gap-1 text-xs">
          {token && (
            <>
              <NavLink to="/account" className={menu}>
                {t("Account")}
              </NavLink>
              <button className={`${menu({})} cursor-pointer`} onClick={signOut}>
                {t("Sign out")}
              </button>
              <span aria-hidden className="mx-1 h-5 w-px bg-chrome-line" />
            </>
          )}
          <div role="group" aria-label={t("Language")} className="flex rounded-md border border-chrome-line p-0.5">
            {LANGS.map((l) => (
              <button
                key={l}
                aria-pressed={lang === l}
                onClick={() => setLang(l)}
                className={`cursor-pointer rounded px-2 py-0.5 font-mono uppercase ${
                  lang === l ? "bg-chrome-line text-chrome-fg" : "text-chrome-muted hover:text-chrome-fg"
                }`}
              >
                {l}
              </button>
            ))}
          </div>
        </div>
      </header>
      <div className="flex min-h-0 flex-1">
        {workspace && <ProjectBrowser ws={ws} />}
        <main id="main" className="drafting min-w-0 flex-1 overflow-auto p-4 text-fg">
          {signInNeeded && !publicPage ? <SignIn /> : <Outlet />}
        </main>
      </div>
      {workspace && <CommandLine ws={ws} />}
      <StatusBar ws={ws} />
    </div>
  );
}
