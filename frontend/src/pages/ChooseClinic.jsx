import { useState } from "react";
import { request, setClinicId } from "../api";
import { ErrorBox, Field, useAction } from "../components/ui";

// After sign-in: pick one of your clinics, or set up a new one.
export default function ChooseClinic({ me, onChosen, onSignOut }) {
  const [form, setForm] = useState({ owner_name: "", name: "", address: "", trn: "" });
  const { busy, error, run } = useAction();
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  const choose = (id) => {
    setClinicId(id);
    onChosen();
  };

  const create = (e) => {
    e.preventDefault();
    run(async () => {
      const clinic = await request("POST", "/clinics", {
        name: form.name,
        owner_name: form.owner_name || null,
        address: form.address || null,
        trn: form.trn || null,
      });
      choose(clinic.id);
    });
  };

  return (
    <div className="mx-auto max-w-md space-y-6 px-4 py-12">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-teal-800">Dental Invoices</h1>
        <button className="link text-sm" onClick={onSignOut}>Sign out</button>
      </div>
      <p className="text-sm text-slate-600">Signed in as {me.email}</p>
      {me.clinics.length > 0 && (
        <div className="card space-y-2">
          <h2 className="font-medium">Your clinics</h2>
          {me.clinics.map((c) => (
            <button key={c.clinic_id} className="btn-secondary w-full justify-between" onClick={() => choose(c.clinic_id)}>
              <span>{c.clinic_name}</span>
              <span className="text-xs capitalize text-slate-500">{c.role}</span>
            </button>
          ))}
        </div>
      )}
      <form onSubmit={create} className="card space-y-3">
        <h2 className="font-medium">{me.clinics.length ? "Set up another clinic" : "Set up your clinic"}</h2>
        <p className="text-xs text-slate-500">
          Joining a clinic as staff? Ask the owner to add {me.email} under Clinic &gt; Doctors and staff, then reload.
        </p>
        {!me.clinics.length && (
          <Field label="Your name (shown on plans as the doctor)">
            <input className="input" autoComplete="name" placeholder="e.g. Dr Sara Ahmed" value={form.owner_name} onChange={set("owner_name")} />
          </Field>
        )}
        <Field label="Clinic name"><input className="input" required value={form.name} onChange={set("name")} /></Field>
        <Field label="Address"><input className="input" value={form.address} onChange={set("address")} /></Field>
        <Field label="TRN (15 digits, needed before taking payments)">
          <input className="input" inputMode="numeric" pattern="\d{15}" value={form.trn} onChange={set("trn")} />
        </Field>
        <ErrorBox error={error} />
        <button className="btn w-full" disabled={busy}>Create clinic</button>
      </form>
    </div>
  );
}
