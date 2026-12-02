import { ArrowLeft } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { ErrorAlert, PageHeader, Spinner } from "../components/ui";
import { VerificationResult } from "../components/VerificationResult";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";

export default function VerificationPage() {
  const { verificationId = "" } = useParams();
  const { data, error, loading } = useAsync(() => api.getVerification(verificationId), [verificationId]);
  return (
    <div className="space-y-6">
      <Link to="/defender/verify" className="inline-flex items-center gap-1 text-sm text-slate-600 hover:text-slate-900">
        <ArrowLeft className="h-4 w-4" /> Verify another image
      </Link>
      <PageHeader title="Verification result" description={data ? `${data.submitted_filename} · record ${data.id}` : verificationId} />
      {loading && <Spinner />}
      {error && <ErrorAlert error={error} />}
      {data && <VerificationResult verification={data} />}
    </div>
  );
}
