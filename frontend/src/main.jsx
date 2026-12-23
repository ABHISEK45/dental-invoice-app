import { Component, StrictMode, useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, NavLink, Route, Routes, useParams } from "react-router-dom";
import { clearClinicId, getClinicId, request, setClinicId } from "./api";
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
import { initials, SessionContext } from "./session";
import { supabase, supabaseConfigured } from "./supabase";
const NAV = [
  ["/dashboard", "Dashboard"],
  ["/patients", "Patients"],
  ["/invoices", "Invoices"],
  ["/procedures", "Price list"],
  ["/settings", "Clinic"],
];

function AccountMenu({ name, email, canSwitch, isOwner, onSwitch, onSignOut }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => {
      if (e.type === "keydown" ? e.key === "Escape" : !ref.current?.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);
  const pick = (action) => () => {
    setOpen(false);
    action();
  };
  return (
    <div className="relative ml-auto" ref={ref}>
      <button
        className="flex h-9 w-9 items-center justify-center rounded-full bg-teal-700 text-sm font-semibold text-white hover:bg-teal-800"
        aria-label="Account menu"
        aria-expanded={open}
        title={name || email}
        onClick={() => setOpen((o) => !o)}
      >
        {initials(name, email)}
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-10 mt-2 w-60 rounded-md border border-slate-200 bg-white py-1 text-sm shadow-lg">
          <div className="border-b border-slate-100 px-3 py-2">
            {name && <div className="font-medium text-slate-900">{name}</div>}
            <div className="truncate text-xs text-slate-500">{email}</div>
          </div>
          <NavLink role="menuitem" to="/settings" className="block px-3 py-2 hover:bg-slate-50" onClick={() => setOpen(false)}>
            Your name and clinic
          </NavLink>
          {(canSwitch || isOwner) && (
            <button role="menuitem" className="block w-full px-3 py-2 text-left hover:bg-slate-50" onClick={pick(onSwitch)}>
              {canSwitch ? "Switch clinic" : "Add another clinic"}
            </button>
          )}
          <button role="menuitem" className="block w-full px-3 py-2 text-left text-red-700 hover:bg-slate-50" onClick={pick(onSignOut)}>
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}

function Layout({ clinicName, menu, children }) {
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
          <AccountMenu {...menu} />
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">{children}</main>
    </div>
  );
}

const Centered = ({ children }) => <div className="mx-auto max-w-md px-4 py-12 text-sm text-slate-600">{children}</div>;

// A fresh page for each patient or plan, so one's form never carries over to another.
function PerItem({ page: Page, param }) {
  return <Page key={useParams()[param]} />;
}

function App() {
  const [session, setSession] = useState(undefined); // undefined while loading
  const [recovering, setRecovering] = useState(false);
  const [me, setMe] = useState(null);
  const [meError, setMeError] = useState(null);
  const [clinicId, setClinic] = useState(getClinicId());
  const [choosing, setChoosing] = useState(false); // asked to switch or add a clinic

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
    setChoosing(false);
    clearClinicId();
    setClinic(null);
    await supabase.auth.signOut();
  };
  const switchClinic = () => {
    setChoosing(true);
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
  if (meError) return <Centered><ErrorBox error={meError} /><button className="btn mt-3 mr-4" onClick={loadMe}>Try again</button><button className="link mt-3" onClick={signOut}>Sign out</button></Centered>;
  if (!me) return <Centered>Loading…</Centered>;

  // With only one clinic there is nothing to choose: go straight in.
  const only = !choosing && me.clinics.length === 1 ? me.clinics[0] : null;
  const membership = only || me.clinics.find((c) => String(c.clinic_id) === String(clinicId));
  if (only && String(getClinicId()) !== String(only.clinic_id)) setClinicId(only.clinic_id);
  if (!membership) {
    return (
      <ChooseClinic
        me={me}
        onChosen={async () => {
          await loadMe();
          setClinic(getClinicId());
          setChoosing(false);
        }}
        onSignOut={signOut}
      />
    );
  }

  const value = {
    email: me.email,
    name: membership.name,
    userId: membership.user_id,
    role: membership.role,
    clinicName: membership.clinic_name,
    memberships: me.clinics,
    reloadMe: loadMe,
  };
  const menu = {
    name: membership.name,
    email: me.email,
    canSwitch: me.clinics.length > 1,
    isOwner: membership.role === "owner",
    onSwitch: switchClinic,
    onSignOut: signOut,
  };
  return (
    <SessionContext.Provider value={value}>
      <Layout clinicName={membership.clinic_name} menu={menu}>
        <Routes>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/patients" element={<Patients />} />
          <Route path="/patients/:patientId" element={<PerItem page={PatientDetail} param="patientId" />} />
          <Route path="/patients/:patientId/plans/new" element={<PerItem page={NewPlan} param="patientId" />} />
          <Route path="/plans/:planId" element={<PerItem page={PlanDetail} param="planId" />} />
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
