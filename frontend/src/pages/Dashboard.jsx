import { useState } from "react";
import { Link } from "react-router-dom";
import { api, downloadFile } from "../api";
import { ErrorBox, Field, Loading, Money, Page, useAction } from "../components/ui";
import { useIsOwner } from "../session";
import { useLoad } from "../useLoad";

const ukDate = (iso) => iso.split("-").reverse().join("/");

function Stat({ label, fils, tone = "" }) {
  return (
    <div className="card">
      <div className="label">{label}</div>
      <div className={`text-lg font-semibold ${tone}`}><Money fils={fils} /></div>
    </div>
  );
}

function Export({ today }) {
  const [month, setMonth] = useState(today.slice(0, 7));
  const { busy, error, run } = useAction();
  return (
    <div className="card flex flex-wrap items-end gap-3">
      <div className="flex-1">
        <h2 className="font-medium">Accountant export</h2>
        <p className="text-sm text-slate-600">
          One Excel file for the month: VAT totals split by 0% and 5%, every invoice and every credit note.
        </p>
      </div>
      <Field label="Month">
        <input className="input" type="month" value={month} onChange={(e) => setMonth(e.target.value)} />
      </Field>
      <button className="btn" disabled={busy} onClick={() => run(() => downloadFile(`/exports/accountant?month=${month}`, `vat-${month}.xlsx`))}>
        Download Excel
      </button>
      <div className="w-full"><ErrorBox error={error} /></div>
    </div>
  );
}

// For a new clinic: what to do first, ticked off as it gets done. Gone once all are done.
function GettingStarted() {
  const steps = useLoad(async () => {
    const [clinic, procedures, patients] = await Promise.all([
      api.get(""),
      api.get("/procedures"),
      api.get("/patients?limit=1"),
    ]);
    return [
      ["Add the clinic's TRN and address", Boolean(clinic.trn && clinic.address), "/settings"],
      ["Add your procedures and prices", procedures.length > 0, "/procedures"],
      ["Add a patient, then a treatment plan", patients.length > 0, "/patients"],
    ];
  });
  if (!steps.data || steps.data.every(([, done]) => done)) return null;
  return (
    <div className="card space-y-2 border-teal-200 bg-teal-50">
      <h2 className="font-medium text-teal-900">Getting started</h2>
      <ol className="space-y-1 text-sm">
        {steps.data.map(([label, done, to], i) => (
          <li key={to} className="flex items-center gap-2">
            <span className={`flex h-5 w-5 items-center justify-center rounded-full text-xs ${done ? "bg-teal-700 text-white" : "border border-teal-700 text-teal-800"}`}>
              {done ? "✓" : i + 1}
            </span>
            {done ? <span className="text-slate-500 line-through">{label}</span> : <Link className="link" to={to}>{label}</Link>}
          </li>
        ))}
      </ol>
    </div>
  );
}

export default function Dashboard() {
  const isOwner = useIsOwner();
  const data = useLoad(() => api.get("/dashboard"));
  const d = data.data;
  return (
    <Page title="Dashboard">
      <Loading {...data}>
        {d && (
          <>
            <GettingStarted />
            <div className="grid gap-3 sm:grid-cols-4">
              <Stat label="Collected today" fils={d.collected_today} />
              <Stat label="Collected this month" fils={d.collected_this_month} />
              <Stat label="Still to be paid on open plans" fils={d.pending_dues} />
              <Stat label="Overdue" fils={d.overdue_total} tone={d.overdue_total ? "text-red-700" : ""} />
            </div>
            <p className="text-xs text-slate-500">Collected amounts are after refunds. Dates are UAE time.</p>

            <div className="card overflow-x-auto">
              <h2 className="mb-2 font-medium">Overdue patients</h2>
              {d.overdue.length ? (
                <table className="table">
                  <thead><tr><th>Patient</th><th>Phone</th><th>Late since</th><th className="text-right">Overdue</th><th></th></tr></thead>
                  <tbody>
                    {d.overdue.map((o) => (
                      <tr key={o.plan_id}>
                        <td><Link className="link" to={`/patients/${o.patient_id}`}>{o.patient_name}</Link></td>
                        <td>{o.phone ? <a className="link" href={`tel:${o.phone}`}>{o.phone}</a> : "—"}</td>
                        <td>{ukDate(o.oldest_due_date)}</td>
                        <td className="text-right text-red-700"><Money fils={o.overdue_amount} /></td>
                        <td className="text-right"><Link className="link" to={`/plans/${o.plan_id}`}>Plan {o.plan_id}</Link></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p className="text-sm text-slate-500">Nobody is behind on payments.</p>
              )}
            </div>

            {isOwner && <Export today={d.today} />}
          </>
        )}
      </Loading>
    </Page>
  );
}
