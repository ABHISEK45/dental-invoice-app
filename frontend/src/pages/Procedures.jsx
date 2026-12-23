import { useState } from "react";
import { api } from "../api";
import { ErrorBox, Field, Loading, Money, Page, useAction } from "../components/ui";
import { formatAED, parseAED } from "../money";
import { useIsOwner } from "../session";
import { useLoad } from "../useLoad";

const CATEGORY = { zero_rated: "0% (zero-rated)", standard: "5% (standard)" };

function ProcedureRow({ procedure, onSaved, canEdit }) {
  const [editing, setEditing] = useState(false);
  const [price, setPrice] = useState(formatAED(procedure.default_price));
  const [category, setCategory] = useState(procedure.vat_category);
  const { busy, error, run } = useAction();

  const save = () =>
    run(async () => {
      const fils = parseAED(price);
      if (fils === null) throw new Error("Enter a price like 1,500.00");
      await api.patch(`/procedures/${procedure.id}`, { default_price: fils, vat_category: category });
      setEditing(false);
      onSaved();
    });

  const cancel = () => {
    setPrice(formatAED(procedure.default_price));
    setCategory(procedure.vat_category);
    setEditing(false);
  };

  if (!editing) {
    return (
      <tr>
        <td>{procedure.name}</td>
        <td className="text-right"><Money fils={procedure.default_price} /></td>
        <td>{CATEGORY[procedure.vat_category]}</td>
        <td className="text-right">{canEdit && <button className="link text-sm" onClick={() => setEditing(true)}>Edit</button>}</td>
      </tr>
    );
  }
  return (
    <tr>
      <td>{procedure.name}<ErrorBox error={error} /></td>
      <td><input className="input text-right" value={price} onChange={(e) => setPrice(e.target.value)} /></td>
      <td>
        <select className="input" value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="zero_rated">{CATEGORY.zero_rated}</option>
          <option value="standard">{CATEGORY.standard}</option>
        </select>
      </td>
      <td className="space-x-2 text-right whitespace-nowrap">
        <button className="btn" disabled={busy} onClick={save}>Save</button>
        <button className="btn-secondary" onClick={cancel}>Cancel</button>
      </td>
    </tr>
  );
}

export default function Procedures() {
  const isOwner = useIsOwner();
  const procedures = useLoad(() => api.get("/procedures"));
  const [form, setForm] = useState({ name: "", price: "", vat_category: "" });
  const { busy, error, run } = useAction();
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  const add = (e) => {
    e.preventDefault();
    run(async () => {
      const fils = parseAED(form.price);
      if (fils === null) throw new Error("Enter a price like 1,500.00");
      await api.post("/procedures", { name: form.name, default_price: fils, vat_category: form.vat_category });
      setForm({ name: "", price: "", vat_category: "" });
      procedures.reload();
    });
  };

  return (
    <Page title="Price list">
      <p className="text-sm text-slate-600">
        Mark each procedure 0% or 5% VAT. Dental treatment is usually zero-rated and cosmetic work is usually
        standard-rated; your accountant decides, the app never guesses. Prices are before VAT.
      </p>
      {isOwner && (
      <form onSubmit={add} className="card grid gap-2 sm:grid-cols-4 sm:items-end">
        <Field label="Procedure"><input className="input" required value={form.name} onChange={set("name")} /></Field>
        <Field label="Price (AED, before VAT)"><input className="input" inputMode="decimal" required value={form.price} onChange={set("price")} /></Field>
        <Field label="VAT">
          <select className="input" required value={form.vat_category} onChange={set("vat_category")}>
            <option value="" disabled>Choose…</option>
            <option value="zero_rated">{CATEGORY.zero_rated}</option>
            <option value="standard">{CATEGORY.standard}</option>
          </select>
        </Field>
        <button className="btn" disabled={busy}>Add procedure</button>
        <div className="sm:col-span-4"><ErrorBox error={error} /></div>
      </form>
      )}
      <div className="card overflow-x-auto">
        <Loading {...procedures}>
          {procedures.data?.length ? (
            <table className="table">
              <thead><tr><th>Procedure</th><th className="text-right">Price</th><th>VAT</th><th></th></tr></thead>
              <tbody>
                {procedures.data.map((p) => <ProcedureRow key={p.id} procedure={p} onSaved={procedures.reload} canEdit={isOwner} />)}
              </tbody>
            </table>
          ) : (
            <p className="text-sm text-slate-500">No procedures yet. Add your first one above.</p>
          )}
        </Loading>
      </div>
    </Page>
  );
}
