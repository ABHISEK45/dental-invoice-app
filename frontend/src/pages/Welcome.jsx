import { useState } from "react";
import { request, setClinicId } from "../api";
import { ErrorBox, Field, useAction } from "../components/ui";

// First screen on a new device: create the clinic, or open one that exists.
export default function Welcome() {
  const [form, setForm] = useState({ name: "", address: "", trn: "" });
  const [existingId, setExistingId] = useState("");
  const { busy, error, run } = useAction();
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  const open = (id) => {
    setClinicId(id);
    window.location.assign("/settings");
  };

  const create = (e) => {
    e.preventDefault();
    run(async () => {
      const clinic = await request("POST", "/clinics", {
        name: form.name,
        address: form.address || null,
        trn: form.trn || null,
      });
      open(clinic.id);
    });
  };

  const openExisting = (e) => {
    e.preventDefault();
    run(async () => {
      const clinic = await request("GET", `/clinics/${Number(existingId)}`);
      open(clinic.id);
    });
  };

  return (
    <div className="mx-auto max-w-md space-y-6 px-4 py-12">
      <div>
        <h1 className="text-2xl font-semibold text-teal-800">Dental Invoices</h1>
        <p className="text-sm text-slate-600">Treatment plans, payment plans and UAE VAT invoices.</p>
      </div>
      <ErrorBox error={error} />
      <form onSubmit={create} className="card space-y-3">
        <h2 className="font-medium">Set up your clinic</h2>
        <Field label="Clinic name">
          <input className="input" required value={form.name} onChange={set("name")} />
        </Field>
        <Field label="Address">
          <input className="input" value={form.address} onChange={set("address")} />
        </Field>
        <Field label="TRN (15 digits, if VAT registered)">
          <input className="input" inputMode="numeric" pattern="\d{15}" value={form.trn} onChange={set("trn")} />
        </Field>
        <button className="btn w-full" disabled={busy}>Create clinic</button>
      </form>
      <form onSubmit={openExisting} className="card flex items-end gap-2">
        <Field label="Already set up? Clinic number" className="flex-1">
          <input className="input" inputMode="numeric" required value={existingId} onChange={(e) => setExistingId(e.target.value)} />
        </Field>
        <button className="btn-secondary" disabled={busy}>Open</button>
      </form>
    </div>
  );
}
