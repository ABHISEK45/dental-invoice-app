"""Invoice and credit note PDFs, rendered from an HTML template with WeasyPrint.

PDFs are made on request from the stored invoice, which never changes once
issued. The Arabic headings need the Noto Sans Arabic font (Debian/Ubuntu
package `fonts-noto-core`), which the Dockerfile installs.
"""

import base64
import threading
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Clinic, CreditNote, Invoice, InvoiceLine, Payment

UAE = ZoneInfo("Asia/Dubai")
METHODS = {"cash": "Cash", "card": "Card", "bank_transfer": "Bank transfer"}

templates = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(["html"]),
)


def aed(fils: int) -> str:
    """12345678 -> '123,456.78'"""
    sign = "-" if fils < 0 else ""
    dirhams, rest = divmod(abs(fils), 100)
    return f"{sign}{dirhams:,}.{rest:02d}"


def uae_date(moment: datetime) -> str:
    return moment.astimezone(UAE).strftime("%d %b %Y")


def logo_data_uri(clinic) -> str | None:
    """The logo inlined into the page, so making the PDF never fetches anything."""
    if not getattr(clinic, "has_logo", False):
        return None
    return f"data:{clinic.logo_type};base64,{base64.b64encode(clinic.logo).decode()}"


def contact_line(clinic) -> str | None:
    """The clinic's phone and email today. (Contact details aren't part of the tax record.)"""
    parts = [p for p in (getattr(clinic, "phone", None), getattr(clinic, "email", None)) if p]
    return " · ".join(parts) or None


# Making a PDF is heavy on processor and memory. One at a time keeps a burst of them from
# slowing everyone else down; each takes about a tenth of a second.
one_at_a_time = threading.Semaphore(1)


def render(context: dict) -> bytes:
    from weasyprint import HTML  # imported here so the API starts even without Pango

    html = templates.get_template("document.html").render(**context)
    with one_at_a_time:
        return HTML(string=html).write_pdf()


def totals(doc) -> dict:
    return {
        "zero_rated": aed(doc.total_zero_rated),
        "standard": aed(doc.total_standard),
        "vat": aed(doc.vat_amount),
        "total": aed(doc.total),
    }


def invoice_pdf(db: Session, invoice: Invoice) -> bytes:
    lines = db.scalars(
        select(InvoiceLine).where(InvoiceLine.invoice_id == invoice.id).order_by(InvoiceLine.id)
    ).all()
    payment = db.get(Payment, invoice.payment_id) if invoice.payment_id else None
    clinic = db.get(Clinic, invoice.clinic_id)
    logo, contact = logo_data_uri(clinic), contact_line(clinic)
    db.commit()  # give the database connection back before the slow part
    return render(
        {
            "title_en": "Tax Invoice",
            "title_ar": "فاتورة ضريبية",
            "number_label_en": "Invoice number",
            "number_label_ar": "رقم الفاتورة",
            "number": invoice.invoice_number,
            "issued_at": uae_date(invoice.issued_at),
            "logo": logo,
            "contact": contact,
            "issued": invoice,
            "payment_method": METHODS.get(payment.method) if payment else None,
            "original": None,
            "lines": [
                {
                    "description": line.description,
                    "vat_rate": line.vat_rate,
                    "amount": aed(line.amount),
                    "vat": aed(line.vat_amount),
                    "total": aed(line.amount + line.vat_amount),
                }
                for line in lines
            ],
            "totals": totals(invoice),
            "grand_label_en": "Total paid",
            "grand_label_ar": "الإجمالي المدفوع",
        }
    )


def credit_note_pdf(db: Session, note: CreditNote) -> bytes:
    invoice = db.get(Invoice, note.invoice_id)
    lines = []
    if note.total_zero_rated:
        lines.append(
            {
                "description": f"Refund (0%): {note.reason}",
                "vat_rate": 0,
                "amount": aed(note.total_zero_rated),
                "vat": aed(0),
                "total": aed(note.total_zero_rated),
            }
        )
    if note.total_standard or note.vat_amount:
        lines.append(
            {
                "description": f"Refund (5%): {note.reason}",
                "vat_rate": 5,
                "amount": aed(note.total_standard),
                "vat": aed(note.vat_amount),
                "total": aed(note.total_standard + note.vat_amount),
            }
        )
    clinic = db.get(Clinic, note.clinic_id)
    logo, contact = logo_data_uri(clinic), contact_line(clinic)
    db.commit()  # give the database connection back before the slow part
    return render(
        {
            "title_en": "Tax Credit Note",
            "title_ar": "إشعار دائن ضريبي",
            "number_label_en": "Credit note number",
            "number_label_ar": "رقم الإشعار الدائن",
            "number": note.credit_note_number,
            "issued_at": uae_date(note.issued_at),
            "logo": logo,
            "contact": contact,
            "issued": note,
            "payment_method": None,
            "original": {"number": invoice.invoice_number, "date": uae_date(invoice.issued_at)},
            "reason": note.reason,
            "lines": lines,
            "totals": totals(note),
            "grand_label_en": "Total refunded",
            "grand_label_ar": "إجمالي المبلغ المسترد",
        }
    )
