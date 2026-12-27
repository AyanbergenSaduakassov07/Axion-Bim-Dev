import { useMutation, useQueryClient } from "@tanstack/react-query";
import { postJson, type Job } from "../api/client";
import { RUNNING } from "../api/queries";
import { useT } from "../i18n";
import { btn, ErrorState } from "../ui";

/** Cancel for a job that is still queued; the server refuses (409) once a worker has started it. */
export function CancelJob({ job }: { job: Job | undefined }) {
  const { t } = useT();
  const qc = useQueryClient();
  const cancel = useMutation({
    mutationFn: (id: number) => postJson<Job>(`/jobs/${id}/cancel`, {}),
    onSuccess: async (next) => {
      await qc.cancelQueries({ queryKey: ["job", next.id] }); // an in-flight poll must not restore "queued"
      qc.setQueryData(["job", next.id], next);
    },
    onError: (_, id) => qc.invalidateQueries({ queryKey: ["job", id] }), // already started or gone: show the real state
  });
  if (!job) return null;
  return (
    <>
      {job.status === "queued" && (
        <button type="button" className={btn} disabled={cancel.isPending} onClick={() => cancel.mutate(job.id)}>
          {t("Cancel job")}
        </button>
      )}
      {RUNNING.has(job.status) && cancel.isError && cancel.variables === job.id && <ErrorState error={cancel.error} />}
      {job.status === "cancelled" && <p role="status">{t("The job was cancelled.")}</p>}
    </>
  );
}
