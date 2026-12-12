import { ArrowUp } from "lucide-react";
import { CopilotMark } from "./CopilotMark";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { useCopilotStatus } from "../api/queries";
import { useT } from "../i18n";
import { btn, Panel, Q } from "../ui";

export const SUGGESTED = [
  "What changed between the last two revisions?",
  "Why did the health index change?",
  "Which elements are missing a material?",
  "What is the beam volume in the latest revision, and how was it computed?",
];

export const EGRESS_OFF = "Copilot is off. This server blocks sending data to external models.";

/** Why Copilot is unavailable, and the one server setting that turns it on. */
export function CopilotOff({ egress }: { egress: boolean }) {
  const { t } = useT();
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-8 text-center">
      <CopilotMark size={28} />
      <p className="text-sm font-medium text-fg">{t(egress ? "Copilot is not configured on this server." : EGRESS_OFF)}</p>
      <p className="text-xs text-muted">{t("Ask your administrator to turn it on.")}</p>
      <details className="text-xs text-muted">
        <summary className="cursor-pointer">{t("For the administrator")}</summary>
        <p className="mt-1">{t("Set this on the server, then restart it:")}</p>
        <code className="mt-1 block rounded-md bg-raised px-2 py-1 font-mono text-fg">
          {egress ? "ANTHROPIC_API_KEY | OPENROUTER_API_KEY | GEMINI_API_KEY" : "AXIOM_COPILOT_EGRESS=on"}
        </code>
      </details>
    </div>
  );
}

/** A question here opens as a draft in the full chat. */
export function CopilotPanel({ projectId }: { projectId: number }) {
  const status = useCopilotStatus();
  const { t } = useT();
  return (
    <Q q={status} rows={1}>
      {(s) => {
        if (s.egress_enabled && s.available) return <CopilotEntry projectId={projectId} />;
        return (
          <Panel title={t("Copilot")}>
            <CopilotOff egress={s.egress_enabled} />
          </Panel>
        );
      }}
    </Q>
  );
}

function CopilotEntry({ projectId }: { projectId: number }) {
  const navigate = useNavigate();
  const [question, setQuestion] = useState("");
  const { t } = useT();

  const open = (q: string) => q.trim() && navigate(`/projects/${projectId}/copilot?q=${encodeURIComponent(q.trim())}`);
  return (
    <Panel
      title={t("Copilot")}
      actions={
        <Link to={`/projects/${projectId}/copilot`} className={`${btn} h-7 text-xs`}>
          {t("Open chats")}
        </Link>
      }
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          open(question);
        }}
        data-composer
        className="flex items-center gap-2 rounded-3xl border border-line bg-bg p-1.5 pl-4 focus-within:border-accent"
      >
        <CopilotMark size={16} className="shrink-0 text-accent" aria-hidden />
        <label htmlFor="copilot-q" className="sr-only">
          {t("Ask about this project")}
        </label>
        <input
          id="copilot-q"
          className="h-8 flex-1 bg-transparent text-sm outline-none placeholder:text-muted"
          maxLength={2000}
          placeholder={t("Ask about revisions, findings, health index or quantities")}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
        />
        <button
          aria-label={t("Ask")}
          disabled={!question.trim()}
          className="flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-full bg-fg text-bg disabled:cursor-not-allowed disabled:opacity-30"
        >
          <ArrowUp size={16} aria-hidden />
        </button>
      </form>
      <div className="mt-2 flex flex-wrap gap-2">
        {SUGGESTED.map((en) => (
          <button key={en} className={`${btn} h-auto rounded-full py-1 text-xs`} onClick={() => open(t(en))}>
            {t(en)}
          </button>
        ))}
      </div>
    </Panel>
  );
}
