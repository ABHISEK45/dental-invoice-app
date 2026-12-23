import { Link } from "react-router-dom";
import { api, pdfUrl } from "../api";
import { Badge, Loading, Money, Page } from "../components/ui";
import { useLoad } from "../useLoad";

export default function Invoices() {
  const data = useLoad(async () => {
    const [invoices, creditNotes, patients] = await Promise.all([
      api.get("/invoices"),
      api.get("/credit-notes"),
      api.get("/patients?limit=200"),
    ]);
    return { invoices: [...invoices].reverse(), creditNotes: [...creditNotes].reverse(), names: Object.fromEntries(patients.map((p) => [p.id, p.name])) };
  });

  return (
    <Page title="Invoices">
      <Loading {...data}>
        {data.data && (
          <>
            <div className="card overflow-x-auto">
              {data.data.invoices.length ? (
                <table className="table">
                  <thead><tr><th>Number</th><th>Date</th><th>Patient</th><th>Status</th><th className="text-right">0%</th><th className="text-right">5%</th><th className="text-right">VAT</th><th className="text-right">Total</th><th></th></tr></thead>
                  <tbody>
                    {data.data.invoices.map((inv) => (
                      <tr key={inv.id}>
                        <td>{inv.invoice_number}</td>
                        <td>{new Date(inv.issued_at).toLocaleDateString("en-GB")}</td>
                        <td><Link className="link" to={`/patients/${inv.patient_id}`}>{data.data.names[inv.patient_id] || `Patient ${inv.patient_id}`}</Link></td>
                        <td><Badge status={inv.status} /></td>
                        <td className="text-right"><Money fils={inv.total_zero_rated} prefix={false} /></td>
                        <td className="text-right"><Money fils={inv.total_standard} prefix={false} /></td>
                        <td className="text-right"><Money fils={inv.vat_amount} prefix={false} /></td>
                        <td className="text-right"><Money fils={inv.total} prefix={false} /></td>
                        <td className="text-right"><a className="link" href={pdfUrl("invoices", inv.id)} target="_blank" rel="noreferrer">PDF</a></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p className="text-sm text-slate-500">No invoices yet.</p>
              )}
            </div>
            {data.data.creditNotes.length > 0 && (
              <div className="card overflow-x-auto">
                <h2 className="mb-2 font-medium">Credit notes</h2>
                <table className="table">
                  <thead><tr><th>Number</th><th>Date</th><th>For invoice</th><th>Reason</th><th className="text-right">VAT</th><th className="text-right">Total</th><th></th></tr></thead>
                  <tbody>
                    {data.data.creditNotes.map((cn) => (
                      <tr key={cn.id}>
                        <td>{cn.credit_note_number}</td>
                        <td>{new Date(cn.issued_at).toLocaleDateString("en-GB")}</td>
                        <td>{cn.invoice_number}</td>
                        <td>{cn.reason}</td>
                        <td className="text-right"><Money fils={cn.vat_amount} prefix={false} /></td>
                        <td className="text-right"><Money fils={cn.total} prefix={false} /></td>
                        <td className="text-right"><a className="link" href={pdfUrl("credit-notes", cn.id)} target="_blank" rel="noreferrer">PDF</a></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </Loading>
    </Page>
  );
}
