import { cloneElement, useId, useState } from "react";
import { formatAED } from "../money";

export function Page({ title, actions, children }) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-semibold">{title}</h1>
        <div className="flex gap-2">{actions}</div>
      </div>
      {children}
    </div>
  );
}

export function ErrorBox({ error }) {
  if (!error) return null;
  return <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</div>;
}

export function Loading({ loading, error, children }) {
  if (error) return <ErrorBox error={error} />;
  if (loading) return <p className="text-sm text-slate-500">Loading…</p>;
  return children;
}

export function Field({ label, children, className = "" }) {
  // An explicit id keeps the label's text as the input's name (a wrapping label
  // would also include a select's option text).
  const id = useId();
  return (
    <div className={className}>
      <label className="label" htmlFor={id}>{label}</label>
      {cloneElement(children, { id })}
    </div>
  );
}

export function Money({ fils, prefix = true }) {
  return <span className="tabular-nums">{prefix ? "AED " : ""}{formatAED(fils)}</span>;
}

const STATUS_COLOURS = {
  draft: "bg-slate-100 text-slate-700",
  accepted: "bg-blue-100 text-blue-800",
  in_progress: "bg-amber-100 text-amber-800",
  completed: "bg-green-100 text-green-800",
  cancelled: "bg-slate-200 text-slate-500",
  due: "bg-slate-100 text-slate-700",
  paid: "bg-green-100 text-green-800",
  overdue: "bg-red-100 text-red-800",
  issued: "bg-green-100 text-green-800",
  credited: "bg-slate-200 text-slate-600",
};

export function Badge({ status }) {
  return (
    <span className={`rounded px-2 py-0.5 text-xs font-medium ${STATUS_COLOURS[status] || "bg-slate-100"}`}>
      {status.replace("_", " ")}
    </span>
  );
}

// Runs an async action and shows its error. Disables the button while it runs.
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const run = async (action) => {
    setBusy(true);
    setError(null);
    try {
      return await action();
    } catch (e) {
      setError(e.message);
      return undefined;
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, run, setError };
}
