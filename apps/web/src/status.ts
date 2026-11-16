import { Check, CircleX, TriangleAlert, Bug, CircleDashed, Info, type LucideIcon } from "lucide-react";

export const STATUS: Record<string, [LucideIcon, string]> = {
  pass: [Check, "text-ok"],
  fail: [CircleX, "text-sev-critical"],
  warning: [TriangleAlert, "text-sev-medium"],
  error: [Bug, "text-sev-high"],
  not_evaluated: [CircleDashed, "text-ne"],
  insufficient_data: [Info, "text-sev-info"],
  not_applicable: [CircleDashed, "text-muted"],
};

export const STATUS_LABELS: Record<string, string> = {
  pass: "pass", fail: "fail", warning: "warning", error: "execution error",
  not_evaluated: "not checked", not_applicable: "not applicable", insufficient_data: "unavailable input",
};
