import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { ErrorBox, Field, Loading, Page, useAction } from "../components/ui";
import { useLoad } from "../useLoad";

function AddPatient({ onClose }) {
  const [form, setForm] = useState({ name: "", phone: "", email: "" });
  const { busy, error, run } = useAction();
  const navigate = useNavigate();
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  const save = (e) => {
    e.preventDefault();
    run(async () => {
      const patient = await api.post("/patients", {
        name: form.name,
        phone: form.phone || null,
        email: form.email || null,
      });
      navigate(`/patients/${patient.id}`);
    });
  };

  return (
    <form onSubmit={save} className="card grid gap-2 sm:grid-cols-4 sm:items-end">
      <Field label="Name"><input className="input" required autoFocus value={form.name} onChange={set("name")} /></Field>
      <Field label="Phone"><input className="input" type="tel" value={form.phone} onChange={set("phone")} /></Field>
      <Field label="Email"><input className="input" type="email" value={form.email} onChange={set("email")} /></Field>
      <div className="flex gap-2">
        <button className="btn" disabled={busy}>Add</button>
        <button type="button" className="btn-secondary" onClick={onClose}>Cancel</button>
      </div>
      <div className="sm:col-span-4"><ErrorBox error={error} /></div>
    </form>
  );
}

function ImportPatients({ onDone }) {
  const [result, setResult] = useState(null);
  const { busy, error, run } = useAction();

  const upload = (e) => {
    e.preventDefault();
    const file = e.target.elements.file.files[0];
    if (!file) return;
    run(async () => {
      const body = new FormData();
      body.append("file", file);
      setResult(await api.post("/patients/import", body));
      onDone();
    });
  };

  return (
    <div className="card space-y-2">
      <form onSubmit={upload} className="flex flex-wrap items-end gap-2">
        <Field label="CSV file with a name column, and optional phone and email columns">
          <input name="file" type="file" accept=".csv,text/csv" required className="text-sm" />
        </Field>
        <button className="btn" disabled={busy}>Import</button>
      </form>
      <ErrorBox error={error} />
      {result && (
        <div className="text-sm">
          <p>
            Added <strong>{result.created}</strong>, skipped <strong>{result.skipped_duplicates}</strong> already on file
            {result.errors.length > 0 && <>, <strong>{result.errors.length}</strong> rows need fixing:</>}
          </p>
          <ul className="list-disc pl-5 text-red-800">
            {result.errors.map((e) => <li key={e.row}>Row {e.row}: {e.error}</li>)}
          </ul>
        </div>
      )}
    </div>
  );
}

const SHOWN = 50;

export default function Patients() {
  const [q, setQ] = useState("");
  const [panel, setPanel] = useState(null);
  const patients = useLoad(() => api.get(`/patients?limit=${SHOWN}&q=${encodeURIComponent(q)}`), [q]);

  return (
    <Page
      title="Patients"
      actions={
        <>
          <button className="btn-secondary" onClick={() => setPanel(panel === "import" ? null : "import")}>Import CSV</button>
          <button className="btn" onClick={() => setPanel(panel === "add" ? null : "add")}>Add patient</button>
        </>
      }
    >
      {panel === "add" && <AddPatient onClose={() => setPanel(null)} />}
      {panel === "import" && <ImportPatients onDone={patients.reload} />}
      <input className="input" type="search" placeholder="Search by name, phone or email" value={q} onChange={(e) => setQ(e.target.value)} />
      <div className="card overflow-x-auto">
        <Loading {...patients}>
          {patients.data?.length ? (
            <table className="table">
              <thead><tr><th>Name</th><th>Phone</th><th>Email</th></tr></thead>
              <tbody>
                {patients.data.map((p) => (
                  <tr key={p.id}>
                    <td><Link className="link" to={`/patients/${p.id}`}>{p.name}</Link></td>
                    <td>{p.phone || "—"}</td>
                    <td>{p.email || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="text-sm text-slate-500">{q ? "No patients match." : "No patients yet."}</p>
          )}
          {patients.data?.length === SHOWN && (
            <p className="mt-3 text-sm text-slate-500">Showing the first {SHOWN}. Search to find anyone else.</p>
          )}
        </Loading>
      </div>
    </Page>
  );
}
