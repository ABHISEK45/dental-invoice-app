import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, NavLink, Route, Routes } from "react-router-dom";
import { getClinicId } from "./api";
import "./index.css";
import Dashboard from "./pages/Dashboard";
import Invoices from "./pages/Invoices";
import NewPlan from "./pages/NewPlan";
import PatientDetail from "./pages/PatientDetail";
import Patients from "./pages/Patients";
import PlanDetail from "./pages/PlanDetail";
import Procedures from "./pages/Procedures";
import Settings from "./pages/Settings";
import Welcome from "./pages/Welcome";

const NAV = [
  ["/dashboard", "Dashboard"],
  ["/patients", "Patients"],
  ["/invoices", "Invoices"],
  ["/procedures", "Price list"],
  ["/settings", "Clinic"],
];

function Layout({ children }) {
  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <span className="font-semibold text-teal-800">Dental Invoices</span>
          <nav className="flex flex-wrap gap-4 text-sm">
            {NAV.map(([to, label]) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) => (isActive ? "font-medium text-teal-700" : "text-slate-600 hover:text-slate-900")}
              >
                {label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">{children}</main>
    </div>
  );
}

function App() {
  if (!getClinicId()) return <Welcome />;
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/patients" element={<Patients />} />
        <Route path="/patients/:patientId" element={<PatientDetail />} />
        <Route path="/patients/:patientId/plans/new" element={<NewPlan />} />
        <Route path="/plans/:planId" element={<PlanDetail />} />
        <Route path="/invoices" element={<Invoices />} />
        <Route path="/procedures" element={<Procedures />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </Layout>
  );
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
