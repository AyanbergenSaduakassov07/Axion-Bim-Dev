import { useParams } from "react-router";
import { useModel, useProjects } from "../api/queries";
import { useT } from "../i18n";
import { PageHeader, Q } from "../ui";
import { UploadCard } from "./UploadCard";

export { JobStatus } from "./UploadCard";

export function Upload() {
  const model = useModel(Number(useParams().modelId));
  const project = useProjects().data?.find((p) => p.id === model.data?.project_id);
  const { t } = useT();

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <PageHeader title={model.data ? t("Upload revision to {model}", { model: model.data.name }) : t("Upload revision")}
        items={model.data ? [
          { label: project?.name ?? t("Project {id}", { id: model.data.project_id }), to: `/projects/${model.data.project_id}` },
          { label: model.data.name, to: `/projects/${model.data.project_id}?model=${model.data.id}` },
        ] : [{ label: t("Projects"), to: "/" }]} />
      <Q q={model}>{(data) => <UploadCard key={data.id} model={data} />}</Q>
    </div>
  );
}
