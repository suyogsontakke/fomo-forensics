import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Shell } from "./components/Shell";
import { Loading } from "./components/ui";
import { useAuth } from "./lib/auth";
import { LoginPage, RegisterPage } from "./pages/Auth";
import { MissionControl } from "./pages/MissionControl";

const Inspector = lazy(() => import("./pages/Inspector"));
const EvidenceBoard = lazy(() => import("./pages/EvidenceBoard"));
const Agents = lazy(() => import("./pages/Agents"));
const AgentDetail = lazy(() => import("./pages/AgentDetail"));
const RunDetail = lazy(() => import("./pages/RunDetail"));
const Findings = lazy(() => import("./pages/Findings"));
const Report = lazy(() => import("./pages/Report"));
const Evaluation = lazy(() => import("./pages/Evaluation"));
const BenchmarkPage = lazy(() => import("./pages/Benchmark"));

function RequireAuth({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const loc = useLocation();
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  return <>{children}</>;
}

export function App() {
  return (
    <ErrorBoundary>
    <Suspense fallback={<div className="p-6"><Loading /></div>}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route element={<RequireAuth><Shell /></RequireAuth>}>
          <Route path="/" element={<Navigate to="/cases" replace />} />
          <Route path="/cases" element={<MissionControl />} />
          <Route path="/cases/:caseId" element={<Inspector />} />
          <Route path="/cases/:caseId/evidence" element={<EvidenceBoard />} />
          <Route path="/cases/:caseId/findings" element={<Findings />} />
          <Route path="/cases/:caseId/report" element={<Report />} />
          <Route path="/cases/:caseId/runs/:runId" element={<RunDetail />} />
          <Route path="/agents" element={<Agents />} />
          <Route path="/agents/:agentId" element={<AgentDetail />} />
          <Route path="/evaluation" element={<Evaluation />} />
          <Route path="/benchmark" element={<BenchmarkPage />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
    </ErrorBoundary>
  );
}

function NotFound() {
  return <div className="text-coal-300"><h1 className="font-serif text-2xl text-ivory-100">Not found</h1><p className="mt-2">This page does not exist in FOMO.</p></div>;
}
