import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { RequireWorkspace } from "./components/RequireWorkspace";
import { Spinner } from "./components/ui";
import { SharedLayout } from "./components/WorkspaceLayout";
import type { WorkspaceId } from "./workspaces";

// Each page is a separate chunk (the charting library loads only with the dashboards).
const LandingPage = lazy(() => import("./pages/LandingPage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));
const NotFoundPage = lazy(() => import("./pages/NotFoundPage"));
// Attacker (red team)
const AttackerDashboard = lazy(() => import("./pages/AttackerDashboard"));
const TargetsPage = lazy(() => import("./pages/TargetsPage"));
const LabPage = lazy(() => import("./pages/LabPage"));
const ExperimentsPage = lazy(() => import("./pages/ExperimentsPage"));
const ExperimentPage = lazy(() => import("./pages/ExperimentPage"));
// Defender (blue team)
const DefenderDashboard = lazy(() => import("./pages/DefenderDashboard"));
const RegisterPage = lazy(() => import("./pages/RegisterPage"));
const ImagesPage = lazy(() => import("./pages/ImagesPage"));
const ImageDetailPage = lazy(() => import("./pages/ImageDetailPage"));
const VerifyPage = lazy(() => import("./pages/VerifyPage"));
const VerificationPage = lazy(() => import("./pages/VerificationPage"));
const DefenderReportsPage = lazy(() => import("./pages/DefenderReportsPage"));
// Instructor overview (admin)
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const ReportsPage = lazy(() => import("./pages/ReportsPage"));

function In({ ws, children }: { ws: WorkspaceId; children: ReactNode }) {
  return <RequireWorkspace id={ws}>{children}</RequireWorkspace>;
}

export default function App() {
  return (
    <Suspense fallback={<Spinner />}>
      <Routes>
        <Route path="/" element={<SharedLayout><LandingPage /></SharedLayout>} />
        <Route path="/settings" element={<SharedLayout><SettingsPage /></SharedLayout>} />

        <Route path="/attacker" element={<In ws="attacker"><AttackerDashboard /></In>} />
        <Route path="/attacker/targets" element={<In ws="attacker"><TargetsPage /></In>} />
        <Route path="/attacker/lab" element={<In ws="attacker"><LabPage /></In>} />
        <Route path="/attacker/experiments" element={<In ws="attacker"><ExperimentsPage /></In>} />
        <Route path="/attacker/experiments/:experimentId" element={<In ws="attacker"><ExperimentPage /></In>} />

        <Route path="/defender" element={<In ws="defender"><DefenderDashboard /></In>} />
        <Route path="/defender/register" element={<In ws="defender"><RegisterPage /></In>} />
        <Route path="/defender/images" element={<In ws="defender"><ImagesPage /></In>} />
        <Route path="/defender/images/:imageId" element={<In ws="defender"><ImageDetailPage /></In>} />
        <Route path="/defender/verify" element={<In ws="defender"><VerifyPage /></In>} />
        <Route path="/defender/records/:verificationId" element={<In ws="defender"><VerificationPage /></In>} />
        <Route path="/defender/reports" element={<In ws="defender"><DefenderReportsPage /></In>} />

        <Route path="/overview" element={<In ws="overview"><DashboardPage /></In>} />
        <Route path="/overview/reports" element={<In ws="overview"><ReportsPage /></In>} />

        {/* Addresses from before the workspaces were separated */}
        <Route path="/register" element={<Navigate to="/defender/register" replace />} />
        <Route path="/images" element={<Navigate to="/defender/images" replace />} />
        <Route path="/verify" element={<Navigate to="/defender/verify" replace />} />
        <Route path="/lab" element={<Navigate to="/attacker/lab" replace />} />
        <Route path="/reports" element={<Navigate to="/overview/reports" replace />} />

        <Route path="*" element={<SharedLayout><NotFoundPage /></SharedLayout>} />
      </Routes>
    </Suspense>
  );
}
