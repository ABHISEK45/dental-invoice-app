import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, openPdf, shareOnWhatsApp } from "../api";
import { Badge, ErrorBox, Field, Loading, Money, Page, useAction } from "../components/ui";
import { useLoad } from "../useLoad";

function PatientForm({ patient, onSaved }) {
  const [form, setForm] = useState({ name: patient.name, phone: patient.phone || "", email: patient.email || "" });
  const { busy, error, run } = useAction();
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const save = (e) => {
    e.preventDefault();
    run(async () => {
      await api.patch(`/patients/${patient.id}`, { name: form.name, phone: form.phone || null, email: form.email || null });
      onSaved();
    });
  };
  return (
    <form onSubmit={save} className="card grid gap-2 sm:grid-cols-4 sm:items-end">
      <Field label="Name"><input className="input" required value={form.name} onChange={set("name")} /></Field>
      <Field label="Phone"><input className="input" type="tel" value={form.phone} onChange={set("phone")} /></Field>
      <Field label="Email"><input className="input" type="email" value={form.email} onChange={set("email")} /></Field>
      <button className="btn-secondary" disabled={busy}>Save changes</button>
      <div className="sm:col-span-4"><ErrorBox error={error} /></div>
    </form>
  );
}

const METHODS = { cash: "Cash", card: "Card", bank_transfer: "Bank transfer" };

export default function PatientDetail() {
  const { patientId } = useParams();
  const data = useLoad(async () => {
    const [patient, balance, plans, invoices, creditNotes, payments] = await Promise.all([
      api.get(`/patients/${patientId}`),
      api.get(`/patients/${patientId}/balance`),
      api.get(`/treatment-plans?patient_id=${patientId}`),
      api.get(`/invoices?patient_id=${patientId}`),
      api.get(`/credit-notes?patient_id=${patientId}`),
      api.get(`/payments?patient_id=${patientId}`),
    ]);
    return { patient, balance, plans, invoices, creditNotes, payments };
  }, [patientId]);

  return (
    <Loading {...data}>
      {data.data && (
        <Page
          title={data.data.patient.name}
          actions={<Link className="btn" to={`/patients/${patientId}/plans/new`}>New treatment plan</Link>}
        >
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="card"><div className="label">Plans total</div><Money fils={data.data.balance.plans_total} /></div>
            <div className="card"><div className="label">Paid</div><Money fils={data.data.balance.paid} /></div>
            <div className="card"><div className="label">Still to pay</div><strong><Money fils={data.data.balance.balance} /></strong></div>
          </div>

          <PatientForm patient={data.data.patient} onSaved={data.reload} />

          <div className="card overflow-x-auto">
            <h2 className="mb-2 font-medium">Treatment plans</h2>
            {data.data.plans.length ? (
              <table className="table">
                <thead><tr><th>Plan</th><th>Treatment</th><th>Status</th><th className="text-right">Total</th><th className="text-right">Balance</th></tr></thead>
                <tbody>
                  {data.data.plans.map((plan) => (
                    <tr key={plan.id}>
                      <td><Link className="link" to={`/plans/${plan.id}`}>Plan {plan.id}</Link></td>
                      <td>{plan.items.map((i) => i.procedure_name).join(", ")}</td>
                      <td><Badge status={plan.status} /></td>
                      <td className="text-right"><Money fils={plan.total} /></td>
                      <td className="text-right"><Money fils={plan.balance} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-sm text-slate-500">No treatment plans yet.</p>
            )}
          </div>

          <div className="card overflow-x-auto">
            <h2 className="mb-2 font-medium">Payments</h2>
            {data.data.payments.length ? (
              <table className="table">
                <thead><tr><th>Date</th><th>Method</th><th>Plan</th><th>Recorded by</th><th className="text-right">Amount</th></tr></thead>
                <tbody>
                  {[...data.data.payments].reverse().map((p) => (
                    <tr key={p.id}>
                      <td>{new Date(p.received_at).toLocaleDateString("en-GB")}</td>
                      <td>{METHODS[p.method] || p.method}</td>
                      <td>{p.treatment_plan_id && <Link className="link" to={`/plans/${p.treatment_plan_id}`}>Plan {p.treatment_plan_id}</Link>}</td>
                      <td className="text-xs text-slate-600">{p.recorded_by}</td>
                      <td className="text-right"><Money fils={p.amount} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-sm text-slate-500">No payments yet.</p>
            )}
          </div>

          <div className="card overflow-x-auto">
            <h2 className="mb-2 font-medium">Invoices and credit notes</h2>
            {data.data.invoices.length ? (
              <table className="table">
                <thead><tr><th>Number</th><th>Date</th><th>Status</th><th className="text-right">VAT</th><th className="text-right">Total</th><th></th></tr></thead>
                <tbody>
                  {data.data.invoices.map((inv) => (
                    <tr key={`i${inv.id}`}>
                      <td>{inv.invoice_number}</td>
                      <td>{new Date(inv.issued_at).toLocaleDateString("en-GB")}</td>
                      <td><Badge status={inv.status} /></td>
                      <td className="text-right"><Money fils={inv.vat_amount} prefix={false} /></td>
                      <td className="text-right"><Money fils={inv.total} /></td>
                      <td className="text-right"><button className="link" onClick={() => openPdf("invoices", inv.id, inv.invoice_number)}>PDF</button>{" "}
                  <button className="link" onClick={() => shareOnWhatsApp("invoices", inv.id)}>WhatsApp</button></td>
                    </tr>
                  ))}
                  {data.data.creditNotes.map((cn) => (
                    <tr key={`c${cn.id}`}>
                      <td>{cn.credit_note_number} <span className="text-xs text-slate-500">for {cn.invoice_number}</span></td>
                      <td>{new Date(cn.issued_at).toLocaleDateString("en-GB")}</td>
                      <td className="text-xs text-slate-600">{cn.reason}</td>
                      <td className="text-right"><Money fils={-cn.vat_amount} prefix={false} /></td>
                      <td className="text-right"><Money fils={-cn.total} /></td>
                      <td className="text-right"><button className="link" onClick={() => openPdf("credit-notes", cn.id, cn.credit_note_number)}>PDF</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-sm text-slate-500">No invoices yet. Invoices are issued when a payment is recorded on a plan.</p>
            )}
          </div>
        </Page>
      )}
    </Loading>
  );
}
