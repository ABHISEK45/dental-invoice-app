import { useEffect, useState } from "react";
import { api, clearClinicId, getClinicId } from "../api";
import { ErrorBox, Field, Loading, Page, useAction } from "../components/ui";
import { useLoad } from "../useLoad";

function ClinicForm({ clinic, onSaved }) {
  const [form, setForm] = useState(clinic);
  const { busy, error, run } = useAction();
  const [saved, setSaved] = useState(false);
  useEffect(() => setForm(clinic), [clinic]);
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  const save = (e) => {
    e.preventDefault();
    setSaved(false);
    run(async () => {
      await api.patch("", {
        name: form.name,
        address: form.address || null,
        trn: form.trn || null,
        invoice_prefix: form.invoice_prefix,
        credit_note_prefix: form.credit_note_prefix,
      });
      setSaved(true);
      onSaved();
    });
  };

  return (
    <form onSubmit={save} className="card grid gap-3 sm:grid-cols-2">
      <Field label="Clinic name"><input className="input" required value={form.name} onChange={set("name")} /></Field>
      <Field label="TRN"><input className="input" inputMode="numeric" pattern="\d{15}" value={form.trn || ""} onChange={set("trn")} /></Field>
      <Field label="Address" className="sm:col-span-2"><input className="input" value={form.address || ""} onChange={set("address")} /></Field>
      <Field label={`Invoice prefix (next: ${form.invoice_prefix}${String(clinic.next_invoice_number).padStart(5, "0")})`}>
        <input className="input" required value={form.invoice_prefix} onChange={set("invoice_prefix")} />
      </Field>
      <Field label={`Credit note prefix (next: ${form.credit_note_prefix}${String(clinic.next_credit_note_number).padStart(5, "0")})`}>
        <input className="input" required value={form.credit_note_prefix} onChange={set("credit_note_prefix")} />
      </Field>
      <div className="flex items-center gap-3 sm:col-span-2">
        <button className="btn" disabled={busy}>Save</button>
        {saved && <span className="text-sm text-green-700">Saved</span>}
      </div>
      <div className="sm:col-span-2"><ErrorBox error={error} /></div>
    </form>
  );
}

function Staff() {
  const users = useLoad(() => api.get("/users"));
  const [form, setForm] = useState({ name: "", email: "", role: "doctor" });
  const { busy, error, run } = useAction();
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  const add = (e) => {
    e.preventDefault();
    run(async () => {
      await api.post("/users", { ...form, name: form.name || null });
      setForm({ name: "", email: "", role: "doctor" });
      users.reload();
    });
  };

  return (
    <div className="card space-y-3">
      <h2 className="font-medium">Doctors and staff</h2>
      <Loading {...users}>
        <table className="table">
          <thead><tr><th>Name</th><th>Email</th><th>Role</th></tr></thead>
          <tbody>
            {(users.data || []).map((u) => (
              <tr key={u.id}><td>{u.name || "—"}</td><td>{u.email}</td><td className="capitalize">{u.role}</td></tr>
            ))}
          </tbody>
        </table>
      </Loading>
      <form onSubmit={add} className="grid gap-2 sm:grid-cols-4 sm:items-end">
        <Field label="Name"><input className="input" value={form.name} onChange={set("name")} /></Field>
        <Field label="Email"><input className="input" type="email" required value={form.email} onChange={set("email")} /></Field>
        <Field label="Role">
          <select className="input" value={form.role} onChange={set("role")}>
            <option value="doctor">Doctor</option>
            <option value="receptionist">Receptionist</option>
            <option value="owner">Owner</option>
          </select>
        </Field>
        <button className="btn" disabled={busy}>Add</button>
      </form>
      <ErrorBox error={error} />
    </div>
  );
}

export default function Settings() {
  const clinic = useLoad(() => api.get(""));
  const switchClinic = () => {
    clearClinicId();
    window.location.assign("/");
  };
  return (
    <Page title="Clinic" actions={<button className="btn-secondary" onClick={switchClinic}>Switch clinic</button>}>
      <p className="text-sm text-slate-600">
        Clinic number <strong>{getClinicId()}</strong>. Use it to open this clinic on another device.
      </p>
      <Loading {...clinic}>{clinic.data && <ClinicForm clinic={clinic.data} onSaved={clinic.reload} />}</Loading>
      <Staff />
    </Page>
  );
}
