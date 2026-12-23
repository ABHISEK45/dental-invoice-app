import { useEffect, useState } from "react";
import { api, logoUrl, request, clinic as clinicPath } from "../api";
import { ErrorBox, Field, Loading, Page, useAction } from "../components/ui";
import { useIsOwner, useSession } from "../session";
import { useLoad } from "../useLoad";

function ClinicForm({ clinic, onSaved, readOnly }) {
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
        phone: form.phone || null,
        email: form.email || null,
        invoice_prefix: form.invoice_prefix,
        credit_note_prefix: form.credit_note_prefix,
      });
      setSaved(true);
      onSaved();
    });
  };

  return (
    <form onSubmit={save} className="card grid gap-3 sm:grid-cols-2">
      <fieldset disabled={readOnly} className="contents">
      <Field label="Clinic name"><input className="input" required value={form.name} onChange={set("name")} /></Field>
      <Field label="TRN"><input className="input" inputMode="numeric" pattern="\d{15}" value={form.trn || ""} onChange={set("trn")} /></Field>
      <Field label="Address" className="sm:col-span-2"><input className="input" value={form.address || ""} onChange={set("address")} /></Field>
      <Field label="Phone (shown on invoices)"><input className="input" type="tel" value={form.phone || ""} onChange={set("phone")} /></Field>
      <Field label="Email (shown on invoices)"><input className="input" type="email" value={form.email || ""} onChange={set("email")} /></Field>
      <Field label={`Invoice prefix (next: ${form.invoice_prefix}${String(clinic.next_invoice_number).padStart(5, "0")})`}>
        <input className="input" required value={form.invoice_prefix} onChange={set("invoice_prefix")} />
      </Field>
      <Field label={`Credit note prefix (next: ${form.credit_note_prefix}${String(clinic.next_credit_note_number).padStart(5, "0")})`}>
        <input className="input" required value={form.credit_note_prefix} onChange={set("credit_note_prefix")} />
      </Field>
      {!readOnly && (
        <div className="flex items-center gap-3 sm:col-span-2">
          <button className="btn" disabled={busy}>Save</button>
          {saved && <span className="text-sm text-green-700">Saved</span>}
        </div>
      )}
      </fieldset>
      <div className="sm:col-span-2"><ErrorBox error={error} /></div>
    </form>
  );
}

function YourName() {
  const { name, email, reloadMe } = useSession();
  const [value, setValue] = useState(name || "");
  const [saved, setSaved] = useState(false);
  const { busy, error, run } = useAction();
  useEffect(() => setValue(name || ""), [name]);
  const save = (e) => {
    e.preventDefault();
    setSaved(false);
    run(async () => {
      await api.patch("/me", { name: value || null });
      await reloadMe();
      setSaved(true);
    });
  };
  return (
    <form onSubmit={save} className="card space-y-3">
      <h2 className="font-medium">Your name</h2>
      <p className="text-sm text-slate-600">Shown in the app and in the doctor list on plans. You sign in as {email}.</p>
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Name" className="min-w-60 flex-1">
          <input className="input" autoComplete="name" placeholder="e.g. Dr Sara Ahmed" value={value} onChange={(e) => setValue(e.target.value)} />
        </Field>
        <button className="btn" disabled={busy}>Save</button>
        {saved && <span className="text-sm text-green-700">Saved</span>}
      </div>
      <ErrorBox error={error} />
    </form>
  );
}

function StaffRow({ user, isOwner, onChange }) {
  const isMe = useSession().userId === user.id;
  const { busy, error, run } = useAction();
  const update = (changes) =>
    run(async () => {
      await api.patch(`/users/${user.id}`, changes);
      onChange();
    });
  return (
    <tr className={user.active ? "" : "text-slate-400"}>
      <td>{user.name || "—"}</td>
      <td>{user.email}{!user.signed_in && <span className="ml-2 text-xs text-slate-500">(hasn't signed in yet)</span>}</td>
      <td>
        {isOwner && !isMe ? (
          <select className="input py-1" value={user.role} disabled={busy} onChange={(e) => update({ role: e.target.value })}>
            <option value="doctor">Doctor</option>
            <option value="receptionist">Receptionist</option>
            <option value="owner">Owner</option>
          </select>
        ) : (
          <span className="capitalize">{user.role}</span>
        )}
        <ErrorBox error={error} />
      </td>
      <td className="text-right">
        {isMe && <span className="text-xs text-slate-500">You</span>}
        {isOwner && !isMe && (
          <button className={user.active ? "btn-danger" : "btn-secondary"} disabled={busy} onClick={() => update({ active: !user.active })}>
            {user.active ? "Remove access" : "Give access"}
          </button>
        )}
      </td>
    </tr>
  );
}

function Staff() {
  const isOwner = useIsOwner();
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
      <p className="text-sm text-slate-600">
        Add someone's email here, then they create an account with that same email to get in. Owners can change
        clinic details, staff, the price list, refunds and the accountant export.
      </p>
      <Loading {...users}>
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr><th>Name</th><th>Email</th><th>Role</th><th></th></tr></thead>
            <tbody>
              {(users.data || []).map((u) => <StaffRow key={u.id} user={u} isOwner={isOwner} onChange={users.reload} />)}
            </tbody>
          </table>
        </div>
      </Loading>
      {isOwner && (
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
      )}
      <ErrorBox error={error} />
    </div>
  );
}

function Logo({ clinic, onChange, isOwner }) {
  const [src, setSrc] = useState(null);
  const { busy, error, run } = useAction();
  useEffect(() => {
    let url;
    if (clinic.has_logo) logoUrl().then((u) => setSrc((url = u))).catch(() => setSrc(null));
    else setSrc(null);
    return () => url && URL.revokeObjectURL(url);
  }, [clinic.has_logo, clinic]);

  const upload = (e) => {
    const file = e.target.files[0];
    if (!file) return;
    run(async () => {
      const body = new FormData();
      body.append("file", file);
      await request("PUT", clinicPath("/logo"), body);
      e.target.value = "";
      onChange();
    });
  };
  const remove = () =>
    run(async () => {
      await request("DELETE", clinicPath("/logo"));
      onChange();
    });

  return (
    <div className="card space-y-3">
      <h2 className="font-medium">Logo</h2>
      <p className="text-sm text-slate-600">Shown at the top of invoices and credit notes. PNG or JPEG, up to 500 KB.</p>
      {src ? <img src={src} alt="Clinic logo" className="max-h-20 max-w-60" /> : <p className="text-sm text-slate-500">No logo yet.</p>}
      {isOwner && (
        <div className="flex flex-wrap items-center gap-3">
          <label className="btn-secondary cursor-pointer">
            {src ? "Change logo" : "Upload logo"}
            <input type="file" accept="image/png,image/jpeg" className="hidden" onChange={upload} disabled={busy} />
          </label>
          {src && <button className="btn-danger" disabled={busy} onClick={remove}>Remove</button>}
        </div>
      )}
      <ErrorBox error={error} />
    </div>
  );
}

export default function Settings() {
  const isOwner = useIsOwner();
  const { name } = useSession();
  const clinic = useLoad(() => api.get(""));
  return (
    <Page title="Clinic">
      <Loading {...clinic}>
        {clinic.data && (
          <>
            <ClinicForm clinic={clinic.data} onSaved={clinic.reload} readOnly={!isOwner} />
            <Logo clinic={clinic.data} onChange={clinic.reload} isOwner={isOwner} />
          </>
        )}
      </Loading>
      <YourName />
      <Staff key={name || ""} />
    </Page>
  );
}
