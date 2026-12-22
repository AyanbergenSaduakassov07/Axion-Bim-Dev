import { Link } from "react-router";
import { usePrecheck } from "../api/queries";
import { useT } from "../i18n";
import { Panel, Q } from "../ui";

const STATUS_TONE = {
  ok: "bg-ok/10 text-ok",
  issues: "bg-sev-medium/10 text-sev-medium",
  not_checked: "bg-raised text-muted",
} as const;

export function PrecheckCard({ auditId }: { auditId: number }) {
  const { t } = useT();
  const precheck = usePrecheck(auditId);
  const statusLabel = { ok: t("No issues found"), issues: t("Issues found"), not_checked: t("Not checked") };
  return (
    <Panel title={t("Pre-check for Госэкспертиза (СП РК 1.02-117)")}>
      <Q q={precheck} rows={4}>
        {({ lines }) => (
          <>
            <ul className="divide-y divide-line/60">
              {lines.map((line) => (
                <li key={line.key} data-testid={`precheck-line-${line.key}`} className="flex items-start justify-between gap-3 py-2.5 first:pt-0">
                  <div className="min-w-0">
                    <div className="text-sm">
                      <Link to={line.href} className="font-medium underline decoration-line underline-offset-4 hover:decoration-current">
                        {line.label}
                      </Link>
                      <span className="ml-2 text-xs text-muted">{line.clauses.join(", ")}</span>
                    </div>
                    <p className="mt-1 text-xs text-muted">
                      {line.evidence}
                      {line.sections_href && <>{" "}<Link to={line.sections_href} className="underline underline-offset-2">{t("Section coverage")}</Link></>}
                    </p>
                  </div>
                  <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_TONE[line.status]}`}>
                    {statusLabel[line.status]}
                  </span>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-xs text-muted">{t("Pre-check, not a Госэкспертиза conclusion")}</p>
          </>
        )}
      </Q>
    </Panel>
  );
}
