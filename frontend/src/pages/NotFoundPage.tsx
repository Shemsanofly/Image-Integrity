import { Link } from "react-router-dom";
import { PageHeader } from "../components/ui";

export default function NotFoundPage() {
  return (
    <div>
      <PageHeader title="Page not found" />
      <Link to="/" className="text-sm text-accent-text hover:underline">
        Choose a workspace
      </Link>
    </div>
  );
}
