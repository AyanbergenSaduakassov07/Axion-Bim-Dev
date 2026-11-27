import { ChevronRight, CornerDownLeft } from "lucide-react";
import type { FormEvent, KeyboardEvent } from "react";
import { useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { useT } from "../i18n";
import { COMMAND_HELP, resolveCommand } from "./commands";
import type { Workspace } from "./workspace";

/** AutoCAD-style command line docked above the status bar. Up/Down recall earlier entries. */
export function CommandLine({ ws }: { ws: Workspace }) {
  const { t } = useT();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [text, setText] = useState("");
  const [history, setHistory] = useState<string[]>([]);
  const [cursor, setCursor] = useState(-1);
  // a message belongs to the page it was given on, so navigating clears it
  const [message, setMessage] = useState<{ text: string; path: string } | null>(null);
  const [help, setHelp] = useState(false);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const result = resolveCommand(text, ws);
    if (!result) return;
    setHistory((h) => [text.trim(), ...h.filter((x) => x !== text.trim())].slice(0, 30));
    setCursor(-1);
    setHelp("help" in result);
    setMessage("say" in result ? { text: t(result.say), path: pathname } : null);
    if ("go" in result) {
      setText("");
      navigate(result.go);
    } else if (!("say" in result)) setText("");
  };

  const recall = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Escape") return setHelp(false);
    if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
    e.preventDefault();
    const next = Math.max(-1, Math.min(history.length - 1, cursor + (e.key === "ArrowUp" ? 1 : -1)));
    setCursor(next);
    setText(next < 0 ? "" : history[next]);
  };

  return (
    <div className="relative hidden border-t border-chrome-line bg-chrome md:block">
      {help && (
        <ul className="absolute bottom-full left-2 mb-1 grid w-80 gap-0.5 rounded-md border border-chrome-line bg-chrome-2 p-2 font-mono text-xs shadow-lg">
          {COMMAND_HELP.map(([words, page]) => (
            <li key={words} className="flex justify-between gap-4">
              <span className="text-brand-300">{words}</span>
              <span className="text-chrome-muted">{t(page)}</span>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={submit} className="flex h-9 items-center gap-2 px-3">
        <label htmlFor="axiom-command" className="flex shrink-0 items-center gap-1 font-mono text-xs text-chrome-muted">
          <ChevronRight aria-hidden className="size-3.5 text-brand-300" />
          {t("Command")}
        </label>
        <input
          id="axiom-command"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={recall}
          autoComplete="off"
          spellCheck={false}
          placeholder={t("Type a command (help) or ask Axiom about this project")}
          className="h-7 min-w-0 flex-1 bg-transparent font-mono text-[13px] text-chrome-fg placeholder:text-chrome-muted/70 focus-visible:outline-offset-4"
        />
        <span role="status" className="shrink-0 font-mono text-xs text-pending empty:hidden">
          {message?.path === pathname ? message.text : null}
        </span>
        <kbd aria-hidden className="hidden items-center gap-1 rounded border border-chrome-line px-1.5 py-0.5 font-mono text-[10px] text-chrome-muted xl:flex">
          <CornerDownLeft className="size-3" /> Enter
        </kbd>
      </form>
    </div>
  );
}
