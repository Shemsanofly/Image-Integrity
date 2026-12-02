import { ArrowLeft } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { ExperimentResult } from "../components/ExperimentResult";
import { Card, ErrorAlert, PageHeader, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";

export default function ExperimentPage() {
  const { experimentId = "" } = useParams();
  const { data, error, loading } = useAsync(() => api.getExperiment(experimentId), [experimentId]);
  return (
    <div className="space-y-6">
      <Link to={data ? `/attacker/lab?image=${data.original_image_id}` : "/attacker/lab"} className="inline-flex items-center gap-1 text-sm text-slate-600 hover:text-slate-900">
        <ArrowLeft className="h-4 w-4" /> Attack lab
      </Link>
      <PageHeader title="Attack experiment" description={experimentId} />
      {loading && <Spinner />}
      {error && <ErrorAlert error={error} />}
      {data && (
        <Card>
          <ExperimentResult experiment={data} />
        </Card>
      )}
    </div>
  );
}
