import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, openPdf, shareOnWhatsApp } from "../api";
import { Badge, ErrorBox, Field, Loading, Money, Page, useAction } from "../components/ui";
import { formatAED, parseAED } from "../money";
import { useIsOwner } from "../session";
import { useLoad } from "../useLoad";

// Today's date on this device (toISOString would give the UTC date, a day behind before 4 AM in the UAE).
const today = () => new Date().toLocaleDateString("en-CA");

function StatusActions({ plan, onChange }) {
  const { busy, error, run } = useAction();
  const move = (status, confirmText) => {
    if (confirmText && !window.confirm(confirmText)) return;
    run(async () => {
      await api.post(`/treatment-plans/${plan.id}/status`, { status });
      onChange();
    });
  };
  return (
    <div className="flex flex-wrap items-center gap-2">
      {plan.status === "draft" && <button className="btn" disabled={busy} onClick={() => move("accepted")}>Patient accepted</button>}
      {plan.status === "accepted" && <button className="btn-secondary" disabled={busy} onClick={() => move("in_progress")}>Start treatment</button>}
      {plan.status === "in_progress" && plan.balance === 0 && (
        <button className="btn" disabled={busy} onClick={() => move("completed")}>Mark completed</button>
      )}
      {!["completed", "cancelled"].includes(plan.status) && (
        <button className="btn-danger" disabled={busy} onClick={() => move("cancelled", "Cancel this plan? If the patient has paid anything, refund it first with a credit note below.")}>
          Cancel plan
        </button>
      )}
      <ErrorBox error={error} />
    </div>
  );
}

function Schedule({ plan, onChange }) {
  const [open, setOpen] = useState(plan.instalments.length === 0);
  const [form, setForm] = useState({ deposit: "", deposit_date: today(), instalments: "3", first_due_date: "", interval_months: "1" });
  const { busy, error, run } = useAction();
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const canChange = !["completed", "cancelled"].includes(plan.status);

  const save = (e) => {
    e.preventDefault();
    run(async () => {
      const deposit = form.deposit ? parseAED(form.deposit) : 0;
      if (deposit === null) throw new Error("Check the deposit");
      await api.put(`/treatment-plans/${plan.id}/schedule`, {
        deposit,
        deposit_date: form.deposit_date,
        instalments: Number(form.instalments),
        first_due_date: form.first_due_date || null,
        interval_months: Number(form.interval_months),
      });
      setOpen(false);
      onChange();
    });
  };

  return (
    <div className="card space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="font-medium">Payment schedule</h2>
        {canChange && !open && <button className="link text-sm" onClick={() => setOpen(true)}>{plan.instalments.length ? "Change schedule" : "Set schedule"}</button>}
      </div>
      {plan.instalments.length > 0 && (
        <table className="table">
          <thead><tr><th>Due</th><th className="text-right">Amount</th><th>Status</th></tr></thead>
          <tbody>
            {plan.instalments.map((i) => (
              <tr key={i.id}>
                <td>{i.due_date.split("-").reverse().join("/")}</td>
                <td className="text-right"><Money fils={i.amount} /></td>
                <td><Badge status={i.status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {open && canChange && (
        <form onSubmit={save} className="grid gap-2 sm:grid-cols-5 sm:items-end">
          <Field label="Deposit (AED)"><input className="input text-right" inputMode="decimal" value={form.deposit} onChange={set("deposit")} /></Field>
          <Field label="Deposit date"><input className="input" type="date" required value={form.deposit_date} onChange={set("deposit_date")} /></Field>
          <Field label="Instalments after deposit"><input className="input" type="number" min="0" max="120" required value={form.instalments} onChange={set("instalments")} /></Field>
          <Field label="First instalment due"><input className="input" type="date" value={form.first_due_date} onChange={set("first_due_date")} /></Field>
          <Field label="Every (months)"><input className="input" type="number" min="1" max="12" required value={form.interval_months} onChange={set("interval_months")} /></Field>
          <div className="flex gap-2 sm:col-span-5">
            <button className="btn" disabled={busy}>Save schedule</button>
            {plan.instalments.length > 0 && <button type="button" className="btn-secondary" onClick={() => setOpen(false)}>Close</button>}
            <span className="self-center text-xs text-slate-500">The last instalment is whatever is left, so the schedule always adds up to the plan total.</span>
          </div>
          <div className="sm:col-span-5"><ErrorBox error={error} /></div>
        </form>
      )}
    </div>
  );
}

function RecordPayment({ plan, onPaid }) {
  const nextDue = plan.instalments.find((i) => i.status !== "paid");
  const [amount, setAmount] = useState(formatAED(nextDue ? Math.min(nextDue.amount, plan.balance) : plan.balance));
  const [method, setMethod] = useState("cash");
  // The same key goes with every try from this form, so a retry can't record the payment twice.
  const [requestKey] = useState(() => crypto.randomUUID());
  const { busy, error, run } = useAction();

  const pay = (e) => {
    e.preventDefault();
    run(async () => {
      const fils = parseAED(amount);
      if (!fils) throw new Error("Enter an amount like 1,350.00");
      const result = await api.post("/payments", { treatment_plan_id: plan.id, amount: fils, method, request_key: requestKey });
      onPaid(result.invoice);
    });
  };

  return (
    <form onSubmit={pay} className="card grid gap-2 sm:grid-cols-4 sm:items-end">
      <h2 className="font-medium sm:col-span-4">Record a payment</h2>
      <Field label={`Amount (AED), balance ${formatAED(plan.balance)}`}>
        <input className="input text-right" inputMode="decimal" required value={amount} onChange={(e) => setAmount(e.target.value)} />
      </Field>
      <Field label="Method">
        <select className="input" value={method} onChange={(e) => setMethod(e.target.value)}>
          <option value="cash">Cash</option>
          <option value="card">Card machine</option>
          <option value="bank_transfer">Bank transfer</option>
        </select>
      </Field>
      <button className="btn" disabled={busy}>Record and issue invoice</button>
      <div className="sm:col-span-4"><ErrorBox error={error} /></div>
    </form>
  );
}

function CreditNoteForm({ invoice, left, onDone }) {
  const [amount, setAmount] = useState(formatAED(left));
  const [reason, setReason] = useState("");
  const [requestKey] = useState(() => crypto.randomUUID()); // a retry can't refund twice
  const { busy, error, run } = useAction();
  const save = (e) => {
    e.preventDefault();
    run(async () => {
      const fils = parseAED(amount);
      if (!fils) throw new Error("Enter the amount to refund");
      await api.post(`/invoices/${invoice.id}/credit-notes`, { amount: fils, reason, request_key: requestKey });
      onDone();
    });
  };
  return (
    <form onSubmit={save} className="mt-2 grid gap-2 rounded-md bg-slate-50 p-2 sm:grid-cols-4 sm:items-end">
      <Field label="Refund (AED)"><input className="input text-right" inputMode="decimal" required value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
      <Field label="Reason" className="sm:col-span-2"><input className="input" required value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
      <button className="btn-danger" disabled={busy}>Issue credit note</button>
      <div className="sm:col-span-4"><ErrorBox error={error} /></div>
    </form>
  );
}

function PlanInvoices({ invoices, creditNotes, onChange }) {
  const isOwner = useIsOwner();
  const [crediting, setCrediting] = useState(null);
  if (!invoices.length) return null;
  const creditedFor = (id) => creditNotes.filter((c) => c.invoice_id === id).reduce((s, c) => s + c.total, 0);
  return (
    <div className="card overflow-x-auto">
      <h2 className="mb-2 font-medium">Invoices for this plan</h2>
      <table className="table">
        <thead><tr><th>Number</th><th>Date</th><th className="text-right">0% part</th><th className="text-right">5% part</th><th className="text-right">VAT</th><th className="text-right">Total</th><th></th></tr></thead>
        <tbody>
          {invoices.map((inv) => {
            const left = inv.total - creditedFor(inv.id);
            const notes = creditNotes.filter((c) => c.invoice_id === inv.id);
            return (
              <tr key={inv.id}>
                <td>
                  {inv.invoice_number} {inv.status === "credited" && <Badge status="credited" />}
                  {notes.map((cn) => (
                    <div key={cn.id} className="text-xs text-slate-600">
                      {cn.credit_note_number}: −<Money fils={cn.total} prefix={false} /> ({cn.reason}){" "}
                      <button className="link" onClick={() => openPdf("credit-notes", cn.id, cn.credit_note_number)}>PDF</button>
                    </div>
                  ))}
                  {crediting === inv.id && <CreditNoteForm invoice={inv} left={left} onDone={() => { setCrediting(null); onChange(); }} />}
                </td>
                <td>{new Date(inv.issued_at).toLocaleDateString("en-GB")}</td>
                <td className="text-right"><Money fils={inv.total_zero_rated} prefix={false} /></td>
                <td className="text-right"><Money fils={inv.total_standard} prefix={false} /></td>
                <td className="text-right"><Money fils={inv.vat_amount} prefix={false} /></td>
                <td className="text-right"><Money fils={inv.total} /></td>
                <td className="space-x-3 text-right whitespace-nowrap">
                  <button className="link" onClick={() => openPdf("invoices", inv.id, inv.invoice_number)}>PDF</button>{" "}
                  <button className="link" onClick={() => shareOnWhatsApp("invoices", inv.id)}>WhatsApp</button>
                  {isOwner && left > 0 && (
                    <button className="link text-red-700" onClick={() => setCrediting(crediting === inv.id ? null : inv.id)}>Refund</button>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default function PlanDetail() {
  const { planId } = useParams();
  const [justIssued, setJustIssued] = useState(null);
  const data = useLoad(async () => {
    const plan = await api.get(`/treatment-plans/${planId}`);
    const [patient, payments, invoices, creditNotes] = await Promise.all([
      api.get(`/patients/${plan.patient_id}`),
      api.get(`/payments?patient_id=${plan.patient_id}`),
      api.get(`/invoices?patient_id=${plan.patient_id}`),
      api.get(`/credit-notes?patient_id=${plan.patient_id}`),
    ]);
    const planPayments = new Set(payments.filter((p) => p.treatment_plan_id === plan.id).map((p) => p.id));
    const planInvoices = invoices.filter((i) => planPayments.has(i.payment_id));
    const invoiceIds = new Set(planInvoices.map((i) => i.id));
    return { plan, patient, invoices: planInvoices, creditNotes: creditNotes.filter((c) => invoiceIds.has(c.invoice_id)) };
  }, [planId]);

  const d = data.data;
  return (
    <Loading {...data}>
      {d && (
        <Page
          title={<>Plan {d.plan.id} <Badge status={d.plan.status} /></>}
          actions={<Link className="btn-secondary" to={`/patients/${d.patient.id}`}>{d.patient.name}</Link>}
        >
          <StatusActions plan={d.plan} onChange={data.reload} />

          <div className="card overflow-x-auto">
            <table className="table">
              <thead><tr><th>Procedure</th><th>Tooth</th><th>Stage</th><th>VAT</th><th className="text-right">Price</th><th className="text-right">Discount</th><th className="text-right">VAT</th><th className="text-right">Total</th></tr></thead>
              <tbody>
                {d.plan.items.map((i) => (
                  <tr key={i.id}>
                    <td>{i.procedure_name}</td>
                    <td>{i.tooth_number || "—"}</td>
                    <td>{i.stage || "—"}</td>
                    <td>{i.vat_category === "standard" ? "5%" : "0%"}</td>
                    <td className="text-right"><Money fils={i.price} prefix={false} /></td>
                    <td className="text-right">{i.discount ? <Money fils={-i.discount} prefix={false} /> : "—"}</td>
                    <td className="text-right"><Money fils={i.vat} prefix={false} /></td>
                    <td className="text-right"><Money fils={i.total} prefix={false} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <dl className="mt-3 ml-auto grid max-w-xs grid-cols-2 gap-1 text-sm">
              <dt>Subtotal</dt><dd className="text-right"><Money fils={d.plan.subtotal} /></dd>
              {d.plan.discount > 0 && <><dt>Discount</dt><dd className="text-right"><Money fils={-d.plan.discount} /></dd></>}
              <dt>VAT</dt><dd className="text-right"><Money fils={d.plan.vat} /></dd>
              <dt className="font-semibold">Total</dt><dd className="text-right font-semibold"><Money fils={d.plan.total} /></dd>
              <dt>Paid</dt><dd className="text-right"><Money fils={d.plan.paid} /></dd>
              <dt className="font-semibold">Still to pay</dt><dd className="text-right font-semibold"><Money fils={d.plan.balance} /></dd>
            </dl>
          </div>

          <Schedule key={d.plan.instalments.map((i) => i.id).join()} plan={d.plan} onChange={data.reload} />

          {justIssued && (
            <div className="rounded-md border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-900">
              Payment recorded. Invoice {justIssued.invoice_number} issued.{" "}
              <button className="link" onClick={() => openPdf("invoices", justIssued.id, justIssued.invoice_number)}>Open PDF</button>{" · "}
              <button className="link" onClick={() => shareOnWhatsApp("invoices", justIssued.id)}>Send by WhatsApp</button>
            </div>
          )}
          {["accepted", "in_progress"].includes(d.plan.status) && d.plan.balance > 0 && (
            <RecordPayment
              // A payment or a new schedule changes what is due next, so start the form again.
              key={[d.plan.paid, ...d.plan.instalments.map((i) => i.id)].join()}
              plan={d.plan} onPaid={(inv) => { setJustIssued(inv); data.reload(); }} />
          )}
          {d.plan.status === "draft" && (
            <p className="text-sm text-slate-600">Payments can be recorded once the patient accepts the plan.</p>
          )}

          <PlanInvoices invoices={d.invoices} creditNotes={d.creditNotes} onChange={data.reload} />
        </Page>
      )}
    </Loading>
  );
}
