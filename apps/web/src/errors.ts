import type { ApiError } from "./api/client";
import type { T } from "./i18n";

// API and job error codes -> user-facing sentences. Keys are literal t() calls so i18n.test.ts checks them.
const CODES: Record<string, (t: T) => string> = {
  network: (t) => t("The server is not reachable. Tell your administrator."),
  internal_error: (t) => t("Something went wrong on the server. Try again; if it repeats, tell your administrator."),
  invalid_host: (t) => t("This address is not allowed on the server. Tell your administrator."),
  validation_error: (t) => t("The request is incomplete or invalid. Check the entered data."),
  invalid_request: (t) => t("The request is incomplete or invalid. Check the entered data."),
  payload_too_large: (t) => t("The file or request is too large."),
  quota_exceeded: (t) => t("The storage quota is used up."),
  insufficient_disk_space: (t) => t("There is not enough disk space on the server."),
  not_found: (t) => t("Not found. It may have been deleted."),
  conflict: (t) => t("The data was changed by someone else. Reload the page and try again."),
  cross_origin_write: (t) => t("The request was blocked for security reasons. Reload the page."),
  copilot_unavailable: (t) => t("The assistant is unavailable now."),
  copilot_busy: (t) => t("The assistant is busy. Try again in a minute."),
  unreadable_ifc: (t) => t("The file could not be read as an IFC model. It may be damaged."),
  unsupported_schema: (t) => t("This IFC schema version is not supported."),
  timeout: (t) => t("Processing took too long and was stopped. The file may be too large."),
  out_of_memory: (t) => t("The server ran out of memory processing this file."),
  worker_crashed: (t) => t("Processing failed (the file may be damaged or too large). Tell your administrator."),
  interrupted: (t) => t("Processing was interrupted. Upload the file again."),
  invalid_input: (t) => t("The upload data is invalid."),
  queue_full: (t) => t("You already have too many uploads queued or running. Wait for one to finish."),
  upload_rate_limited: (t) => t("The hourly upload limit is reached. Try again later."),
  job_already_started: (t) => t("Processing has already started, so this job can no longer be cancelled."),
  gate_undecided: (t) => t("The delivery gate is undecided, so there is nothing to certify yet."),
  concept_not_certifiable: (t) => t("Concept-stage models do not receive a delivery certificate."),
};

/** Localized sentence for a known error code, else null so callers fall back to the raw message. */
export function codeText(t: T, code: string | null | undefined): string | null {
  return code && CODES[code] ? CODES[code](t) : null;
}

export const errorCode = (e: Error): string | undefined => (e as Partial<ApiError>).code;
