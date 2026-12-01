import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { Spinner } from "./components/ui";

// Each page is a separate chunk; e.g. the charting library is only loaded with the dashboard.
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const ExperimentPage = lazy(() => import("./pages/ExperimentPage"));
const ImageDetailPage = lazy(() => import("./pages/ImageDetailPage"));
const ImagesPage = lazy(() => import("./pages/ImagesPage"));
const LabPage = lazy(() => import("./pages/LabPage"));
const NotFoundPage = lazy(() => import("./pages/NotFoundPage"));
const RegisterPage = lazy(() => import("./pages/RegisterPage"));
const ReportsPage = lazy(() => import("./pages/ReportsPage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));
const VerificationPage = lazy(() => import("./pages/VerificationPage"));
const VerifyPage = lazy(() => import("./pages/VerifyPage"));

export default function App() {
  return (
    <Layout>
      <Suspense fallback={<Spinner />}>
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/images" element={<ImagesPage />} />
          <Route path="/images/:imageId" element={<ImageDetailPage />} />
          <Route path="/lab" element={<LabPage />} />
          <Route path="/lab/experiments/:experimentId" element={<ExperimentPage />} />
          <Route path="/verify" element={<VerifyPage />} />
          <Route path="/verify/records/:verificationId" element={<VerificationPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </Suspense>
    </Layout>
  );
}
