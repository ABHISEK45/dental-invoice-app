import { Component, StrictMode, useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, NavLink, Route, Routes } from "react-router-dom";
import { clearClinicId, getClinicId, request } from "./api";
import { ErrorBox } from "./components/ui";
import "./index.css";
import ChooseClinic from "./pages/ChooseClinic";
import Dashboard from "./pages/Dashboard";
import Invoices from "./pages/Invoices";
import NewPlan from "./pages/NewPlan";
import PatientDetail from "./pages/PatientDetail";
import Patients from "./pages/Patients";
import PlanDetail from "./pages/PlanDetail";
import Procedures from "./pages/Procedures";
import Settings from "./pages/Settings";
import SignIn, { SetNewPassword } from "./pages/SignIn";
import { SessionContext } from "./session";
import { supabase, supabaseConfigured } from "./supabase";
const NAV = [
  ["/dashboard", "Dashboard"],
  ["/patients", "Patients"],
  ["/invoices", "Invoices"],
  ["/procedures", "Price list"],
  ["/settings", "Clinic"],
];

function Layout({ clinicName, email, onSwitch, onSignOut, children }) {
  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <span className="font-semibold text-teal-800">{clinicName}</span>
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
          <div className="ml-auto flex items-center gap-3 text-xs text-slate-500">
            <span className="hidden sm:inline">{email}</span>
            <button className="link" onClick={onSwitch}>Switch clinic</button>
            <button className="link" onClick={onSignOut}>Sign out</button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">{children}</main>
    </div>
  );
}

const Centered = ({ children }) => <div className="mx-auto max-w-md px-4 py-12 text-sm text-slate-600">{children}</div>;

function App() {
  const [session, setSession] = useState(undefined); // undefined while loading
  const [recovering, setRecovering] = useState(false);
  const [me, setMe] = useState(null);
  const [meError, setMeError] = useState(null);
  const [clinicId, setClinic] = useState(getClinicId());

  useEffect(() => {
    if (!supabase) return undefined;
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data } = supabase.auth.onAuthStateChange((event, next) => {
      setSession(next);
      if (event === "PASSWORD_RECOVERY") setRecovering(true);
    });
    return () => data.subscription.unsubscribe();
  }, []);

  const userId = session?.user?.id;
  const loadMe = useCallback(async () => {
    setMeError(null);
    try {
      setMe(await request("GET", "/me"));
    } catch (error) {
      setMeError(error.message);
    }
  }, []);
  useEffect(() => {
    setMe(null);
    if (userId) loadMe();
  }, [userId, loadMe]);

  const signOut = async () => {
    clearClinicId();
    setClinic(null);
    await supabase.auth.signOut();
  };
  const switchClinic = () => {
    clearClinicId();
    setClinic(null);
    loadMe();
  };

  if (!supabaseConfigured) {
    return <Centered>Sign-in isn't set up: add VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY (see frontend/README.md).</Centered>;
  }
  if (session === undefined) return <Centered>Loading…</Centered>;
  if (recovering) return <SetNewPassword onDone={() => setRecovering(false)} />;
  if (!session) return <SignIn />;
  if (meError) return <Centered><ErrorBox error={meError} /><button className="link mt-3" onClick={signOut}>Sign out</button></Centered>;
  if (!me) return <Centered>Loading…</Centered>;

  const membership = me.clinics.find((c) => String(c.clinic_id) === String(clinicId));
  if (!membership) {
    return (
      <ChooseClinic
        me={me}
        onChosen={async () => {
          await loadMe();
          setClinic(getClinicId());
        }}
        onSignOut={signOut}
      />
    );
  }

  const value = { email: me.email, userId: membership.user_id, role: membership.role, clinicName: membership.clinic_name, memberships: me.clinics };
  return (
    <SessionContext.Provider value={value}>
      <Layout clinicName={membership.clinic_name} email={me.email} onSwitch={switchClinic} onSignOut={signOut}>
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
    </SessionContext.Provider>
  );
}

// A bug on one screen shows a message instead of a blank page.
class CrashMessage extends Component {
  state = { crashed: false };
  static getDerivedStateFromError() {
    return { crashed: true };
  }
  render() {
    if (!this.state.crashed) return this.props.children;
    return (
      <Centered>
        <ErrorBox error="Something went wrong on this screen. Your saved data is safe." />
        <button className="btn mt-3" onClick={() => window.location.assign("/")}>Start again</button>
      </Centered>
    );
  }
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <CrashMessage>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </CrashMessage>
  </StrictMode>,
);
