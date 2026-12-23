import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { ErrorBox, Field, Loading, Money, Page, useAction } from "../components/ui";
import { formatAED, parseAED } from "../money";
import { useLoad } from "../useLoad";

const emptyRow = () => ({ key: Math.random(), procedure_id: "", price: "", tooth_number: "", stage: "" });

export default function NewPlan() {
  const { patientId } = useParams();
  const navigate = useNavigate();
  const data = useLoad(async () => {
    const [patient, procedures, users] = await Promise.all([
      api.get(`/patients/${patientId}`),
      api.get("/procedures"),
      api.get("/users"),
    ]);
    return { patient, procedures, doctors: users.filter((u) => u.role !== "receptionist") };
  }, [patientId]);
  const [rows, setRows] = useState([emptyRow()]);
  const [doctorId, setDoctorId] = useState("");
  const [discount, setDiscount] = useState("");
  const { busy, error, run } = useAction();

  const procedures = data.data?.procedures || [];
  const byId = Object.fromEntries(procedures.map((p) => [String(p.id), p]));
  const update = (key, field, value) =>
    setRows(rows.map((r) => {
      if (r.key !== key) return r;
      const next = { ...r, [field]: value };
      if (field === "procedure_id" && byId[value]) next.price = formatAED(byId[value].default_price);
      return next;
    }));
  const subtotal = rows.reduce((sum, r) => sum + (parseAED(r.price) || 0), 0);

  const save = (e) => {
    e.preventDefault();
    run(async () => {
      const items = rows.filter((r) => r.procedure_id).map((r) => {
        const price = parseAED(r.price);
        if (price === null) throw new Error(`Check the price for ${byId[r.procedure_id].name}`);
        return {
          procedure_id: Number(r.procedure_id),
          price,
          tooth_number: r.tooth_number || null,
          stage: r.stage || null,
        };
      });
      if (!items.length) throw new Error("Add at least one procedure");
      const discountFils = discount ? parseAED(discount) : 0;
      if (discountFils === null) throw new Error("Check the discount");
      const plan = await api.post("/treatment-plans", {
        patient_id: Number(patientId),
        doctor_id: doctorId ? Number(doctorId) : null,
        discount: discountFils,
        items,
      });
      navigate(`/plans/${plan.id}`);
    });
  };

  return (
    <Loading {...data}>
      {data.data && (
        <Page title={`New treatment plan for ${data.data.patient.name}`}>
          {!procedures.length && <ErrorBox error="Add procedures to the price list first." />}
          <form onSubmit={save} className="space-y-4">
            <div className="card space-y-3">
              {rows.map((row) => (
                <div key={row.key} className="grid gap-2 sm:grid-cols-12 sm:items-end">
                  <Field label="Procedure" className="sm:col-span-4">
                    <select className="input" value={row.procedure_id} onChange={(e) => update(row.key, "procedure_id", e.target.value)}>
                      <option value="">Choose…</option>
                      {procedures.map((p) => (
                        <option key={p.id} value={p.id}>{p.name} ({p.vat_category === "standard" ? "5%" : "0%"})</option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Tooth" className="sm:col-span-1">
                    <input className="input" value={row.tooth_number} onChange={(e) => update(row.key, "tooth_number", e.target.value)} />
                  </Field>
                  <Field label="Stage" className="sm:col-span-3">
                    <input className="input" placeholder="e.g. Implant placement" value={row.stage} onChange={(e) => update(row.key, "stage", e.target.value)} />
                  </Field>
                  <Field label="Price (AED, before VAT)" className="sm:col-span-3">
                    <input className="input text-right" inputMode="decimal" value={row.price} onChange={(e) => update(row.key, "price", e.target.value)} />
                  </Field>
                  <button type="button" className="btn-secondary sm:col-span-1" onClick={() => setRows(rows.filter((r) => r.key !== row.key))} disabled={rows.length === 1}>
                    Remove
                  </button>
                </div>
              ))}
              <button type="button" className="btn-secondary" onClick={() => setRows([...rows, emptyRow()])}>Add procedure</button>
            </div>
            <div className="card grid gap-3 sm:grid-cols-3 sm:items-end">
              <Field label="Doctor">
                <select className="input" value={doctorId} onChange={(e) => setDoctorId(e.target.value)}>
                  <option value="">—</option>
                  {data.data.doctors.map((d) => <option key={d.id} value={d.id}>{d.name || d.email}</option>)}
                </select>
              </Field>
              <Field label="Discount (AED, taken off before VAT)">
                <input className="input text-right" inputMode="decimal" value={discount} onChange={(e) => setDiscount(e.target.value)} />
              </Field>
              <div className="text-sm text-slate-600">
                Subtotal before VAT and discount: <strong><Money fils={subtotal} /></strong>
                <br />VAT and the final total are worked out when you save.
              </div>
            </div>
            <ErrorBox error={error} />
            <button className="btn" disabled={busy}>Create plan</button>
          </form>
        </Page>
      )}
    </Loading>
  );
}
