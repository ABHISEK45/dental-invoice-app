import { useState } from "react";
import { Link } from "react-router-dom";
import { api, openPdf } from "../api";
import { Badge, Loading, Money, Page } from "../components/ui";
import { useLoad } from "../useLoad";

const PAGE = 50;

// Newest first, 50 at a time. Asks for one extra row to know if there are more.
function usePages(path) {
  const [page, setPage] = useState(0);
  const load = useLoad(() => api.get(`${path}?newest_first=true&limit=${PAGE + 1}&offset=${page * PAGE}`), [path, page]);
  return { ...load, page, setPage, rows: (load.data || []).slice(0, PAGE), more: (load.data || []).length > PAGE };
}

function Pager({ page, setPage, more, loading }) {
  if (!page && !more) return null;
  return (
    <div className="mt-3 flex items-center gap-3 text-sm">
      <button className="btn-secondary" disabled={!page || loading} onClick={() => setPage(page - 1)}>Newer</button>
      <span className="text-slate-500">Page {page + 1}</span>
      <button className="btn-secondary" disabled={!more || loading} onClick={() => setPage(page + 1)}>Older</button>
    </div>
  );
}

export default function Invoices() {
  const invoices = usePages("/invoices");
  const creditNotes = usePages("/credit-notes");

  return (
    <Page title="Invoices">
      <Loading error={invoices.error || creditNotes.error} loading={!invoices.data || !creditNotes.data}>
        {invoices.data && creditNotes.data && (
          <>
            <div className="card overflow-x-auto">
              {invoices.rows.length ? (
                <table className="table">
                  <thead><tr><th>Number</th><th>Date</th><th>Patient</th><th>Status</th><th className="text-right">0%</th><th className="text-right">5%</th><th className="text-right">VAT</th><th className="text-right">Total</th><th></th></tr></thead>
                  <tbody>
                    {invoices.rows.map((inv) => (
                      <tr key={inv.id}>
                        <td>{inv.invoice_number}</td>
                        <td>{new Date(inv.issued_at).toLocaleDateString("en-GB")}</td>
                        <td><Link className="link" to={`/patients/${inv.patient_id}`}>{inv.patient_name || `Patient ${inv.patient_id}`}</Link></td>
                        <td><Badge status={inv.status} /></td>
                        <td className="text-right"><Money fils={inv.total_zero_rated} prefix={false} /></td>
                        <td className="text-right"><Money fils={inv.total_standard} prefix={false} /></td>
                        <td className="text-right"><Money fils={inv.vat_amount} prefix={false} /></td>
                        <td className="text-right"><Money fils={inv.total} prefix={false} /></td>
                        <td className="text-right"><button className="link" onClick={() => openPdf("invoices", inv.id, inv.invoice_number)}>PDF</button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p className="text-sm text-slate-500">No invoices yet.</p>
              )}
              <Pager {...invoices} />
            </div>
            {creditNotes.rows.length > 0 && (
              <div className="card overflow-x-auto">
                <h2 className="mb-2 font-medium">Credit notes</h2>
                <table className="table">
                  <thead><tr><th>Number</th><th>Date</th><th>For invoice</th><th>Reason</th><th className="text-right">VAT</th><th className="text-right">Total</th><th></th></tr></thead>
                  <tbody>
                    {creditNotes.rows.map((cn) => (
                      <tr key={cn.id}>
                        <td>{cn.credit_note_number}</td>
                        <td>{new Date(cn.issued_at).toLocaleDateString("en-GB")}</td>
                        <td>{cn.invoice_number}</td>
                        <td>{cn.reason}</td>
                        <td className="text-right"><Money fils={cn.vat_amount} prefix={false} /></td>
                        <td className="text-right"><Money fils={cn.total} prefix={false} /></td>
                        <td className="text-right"><button className="link" onClick={() => openPdf("credit-notes", cn.id, cn.credit_note_number)}>PDF</button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <Pager {...creditNotes} />
              </div>
            )}
          </>
        )}
      </Loading>
    </Page>
  );
}
