import { Check, Copy } from "lucide-react";
import { createElement, useState } from "react";
import type { T } from "../i18n";

type ElementLabel = {
  name?: string | null;
  ifcClass?: string | null;
  storey?: string | null;
  axes?: string | null;
};

export function elementLabel(t: T, { name, ifcClass, storey, axes }: ElementLabel): string {
  const readableClass = ifcClass?.replace(/^Ifc/, "")
    .replace(/([A-Z])([A-Z][a-z])/g, "$1 $2")
    .replace(/([a-z\d])([A-Z])/g, "$1 $2");
  return [name?.trim() || t(readableClass || "Element"), storey?.trim(), axes?.trim() && t("axes {axes}", { axes: axes.trim() })]
    .filter(Boolean).join(", ");
}

export function GlobalIdCopy({ value, t }: { value: string; t: T }) {
  const [feedback, setFeedback] = useState<{ value: string; copied: boolean }>();
  const result = feedback?.value === value ? feedback.copied : undefined;
  const label = t("Copy GlobalId");
  return createElement("span", { className: "block text-xs text-muted" },
    createElement("button", {
      type: "button",
      className: "inline-flex cursor-pointer items-center gap-1 whitespace-nowrap font-mono hover:text-fg hover:underline",
      title: label,
      "aria-label": `${label} ${value}`,
      onClick: async (event: React.MouseEvent) => {
        event.stopPropagation();
        try {
          await navigator.clipboard.writeText(value);
          setFeedback({ value, copied: true });
        } catch {
          setFeedback({ value, copied: false });
        }
      },
    }, value, createElement(result ? Check : Copy, { size: 12, "aria-hidden": true })),
    createElement("span", { className: "sr-only", role: "status" },
      result === undefined ? null : t(result ? "Copied" : "Could not copy GlobalId")),
  );
}
