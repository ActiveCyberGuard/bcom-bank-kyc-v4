import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Spinner } from "./components/ui";
import { useAuth } from "./hooks/useAuth";
import AppLayout from "./layouts/AppLayout";
import AccountSuccess from "./pages/AccountSuccess";
import ApplicationDetail from "./pages/ApplicationDetail";
import Applications from "./pages/Applications";
import Audit from "./pages/Audit";
import Dashboard from "./pages/Dashboard";
import Login from "./pages/Login";
import Pipeline from "./pages/Pipeline";
import Transactions from "./pages/Transactions";
import RiskRules from "./pages/RiskRules";
import System from "./pages/System";
import Users from "./pages/Users";
import Wizard from "./pages/Wizard";
import type { Role } from "./types";

function Guard({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const { user } = useAuth();
  if (roles && user && !roles.includes(user.role)) {
    return <div className="card mx-auto mt-16 max-w-md p-8 text-center"><h1 className="text-xl font-bold">Access denied</h1><p className="mt-2 text-sm text-slate-500">Your role does not have permission to view this page.</p></div>;
  }
  return <>{children}</>;
}

export default function App() {
  const { user, loading } = useAuth();
  if (loading) return <div className="flex min-h-screen items-center justify-center"><Spinner /></div>;
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route element={user ? <AppLayout /> : <Navigate to="/login" replace />}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/applications" element={<Guard roles={["officer", "reviewer", "compliance", "admin"]}><Applications /></Guard>} />
          <Route path="/applications/new" element={<Guard roles={["officer"]}><Wizard /></Guard>} />
          <Route path="/applications/:ref/edit" element={<Guard roles={["officer"]}><Wizard /></Guard>} />
          <Route path="/applications/:ref" element={<Guard roles={["officer", "reviewer", "compliance", "admin"]}><ApplicationDetail /></Guard>} />
          <Route path="/applications/:ref/account" element={<Guard roles={["officer", "reviewer", "compliance", "admin"]}><AccountSuccess /></Guard>} />
          <Route path="/review" element={<Guard roles={["reviewer"]}><Applications fixedStatus="PENDING_REVIEW" title="Approval center" subtitle="Applications awaiting your maker-checker review." /></Guard>} />
          <Route path="/compliance" element={<Guard roles={["compliance"]}><Applications fixedStatus="PENDING_COMPLIANCE" title="Compliance center" subtitle="High-risk cases, sanctions matches and PEP flags awaiting compliance approval." /></Guard>} />
          <Route path="/audit" element={<Guard roles={["admin", "compliance"]}><Audit /></Guard>} />
          <Route path="/risk-rules" element={<Guard roles={["admin", "compliance"]}><RiskRules /></Guard>} />
          <Route path="/users" element={<Guard roles={["admin"]}><Users /></Guard>} />
          <Route path="/pipeline" element={<Guard roles={["maintainer"]}><Pipeline /></Guard>} />
          <Route path="/transactions" element={<Guard roles={["officer", "compliance", "admin"]}><Transactions /></Guard>} />
          <Route path="/system" element={<Guard roles={["admin", "maintainer"]}><System /></Guard>} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
