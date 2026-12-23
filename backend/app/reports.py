"""Dashboard numbers and the monthly accountant export.

"Today" and "this month" are in UAE time (Asia/Dubai).
"""

import io
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.billing import plans_money
from app.models import CreditNote, Instalment, Invoice, Patient, Payment, TreatmentPlan

UAE = ZoneInfo("Asia/Dubai")


def uae_today() -> date:
    return datetime.now(UAE).date()


def day_start(day: date) -> datetime:
    """Midnight UAE time on `day`, as an aware datetime."""
    return datetime.combine(day, time.min, tzinfo=UAE)


def month_range(month: date) -> tuple[datetime, datetime]:
    start = month.replace(day=1)
    end = (start + timedelta(days=32)).replace(day=1)
    return day_start(start), day_start(end)


def collected(db: Session, clinic_id: int, start: datetime, end: datetime) -> int:
    """Payments received minus refunds (credit notes) issued in [start, end)."""
    paid = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.clinic_id == clinic_id, Payment.received_at >= start, Payment.received_at < end
        )
    )
    refunded = db.scalar(
        select(func.coalesce(func.sum(CreditNote.total), 0)).where(
            CreditNote.clinic_id == clinic_id, CreditNote.issued_at >= start, CreditNote.issued_at < end
        )
    )
    return paid - refunded


@dataclass
class OverduePlan:
    patient_id: int
    patient_name: str
    phone: str | None
    plan_id: int
    overdue_amount: int
    oldest_due_date: date


def dashboard(db: Session, clinic_id: int, today: date | None = None) -> dict:
    today = today or uae_today()
    month_start, month_end = month_range(today)
    tomorrow = day_start(today + timedelta(days=1))

    plans = db.scalars(
        select(TreatmentPlan).where(
            TreatmentPlan.clinic_id == clinic_id,
            TreatmentPlan.status.in_(("accepted", "in_progress")),
        )
    ).all()
    pending = 0
    overdue: list[OverduePlan] = []
    money_by_plan = plans_money(db, plans)
    past_due_by_plan: dict[int, list[Instalment]] = {}
    for instalment in db.scalars(
        select(Instalment)
        .join(TreatmentPlan, TreatmentPlan.id == Instalment.treatment_plan_id)
        .where(
            Instalment.clinic_id == clinic_id,
            Instalment.due_date < today,
            TreatmentPlan.status.in_(("accepted", "in_progress")),
        )
        .order_by(Instalment.due_date, Instalment.id)
    ):
        past_due_by_plan.setdefault(instalment.treatment_plan_id, []).append(instalment)
    late = []
    for plan in plans:
        money = money_by_plan[plan.id]
        pending += money.balance
        past_due = past_due_by_plan.get(plan.id, [])
        # Money paid covers the earliest instalments first.
        owed = sum(i.amount for i in past_due) - money.paid
        if owed > 0:
            oldest = next((i.due_date for i in past_due if i.status != "paid"), past_due[-1].due_date)
            late.append((plan, owed, oldest))
    patients = {
        p.id: p
        for p in db.scalars(select(Patient).where(Patient.id.in_({plan.patient_id for plan, _, _ in late})))
    }
    for plan, owed, oldest in late:
        patient = patients[plan.patient_id]
        overdue.append(OverduePlan(patient.id, patient.name, patient.phone, plan.id, owed, oldest))
    overdue.sort(key=lambda o: o.oldest_due_date)

    return {
        "today": today,
        "collected_today": collected(db, clinic_id, day_start(today), tomorrow),
        "collected_this_month": collected(db, clinic_id, month_start, month_end),
        "pending_dues": pending,
        "overdue_total": sum(o.overdue_amount for o in overdue),
        "overdue": overdue,
    }


# Accountant export

AED_FORMAT = "#,##0.00"


def aed(fils: int) -> Decimal:
    return Decimal(fils) / 100


def accountant_export(db: Session, clinic_id: int, month: date) -> bytes:
    """Excel workbook for one month: VAT summary, invoices and credit notes."""
    start, end = month_range(month)
    invoices = db.execute(
        select(Invoice, Invoice.patient_name)
        .where(
            Invoice.clinic_id == clinic_id,
            Invoice.status != "draft",
            Invoice.issued_at >= start,
            Invoice.issued_at < end,
        )
        .order_by(Invoice.issued_at, Invoice.id)
    ).all()
    notes = db.execute(
        select(CreditNote, Invoice.invoice_number, CreditNote.patient_name)
        .join(Invoice, Invoice.id == CreditNote.invoice_id)
        .where(CreditNote.clinic_id == clinic_id, CreditNote.issued_at >= start, CreditNote.issued_at < end)
        .order_by(CreditNote.issued_at, CreditNote.id)
    ).all()

    def total(rows, field):
        return sum(getattr(row[0], field) for row in rows)

    book = Workbook()
    summary = book.active
    summary.title = "VAT summary"
    summary.append([f"VAT summary for {month:%B %Y}", "", "", ""])
    summary.append([])
    summary.append(["", "Invoices", "Credit notes", "Net for the month"])
    for label, field in (
        ("Standard-rated (5%) supplies, before VAT", "total_standard"),
        ("VAT at 5%", "vat_amount"),
        ("Zero-rated (0%) supplies", "total_zero_rated"),
        ("Total received", "total"),
    ):
        issued, credited = total(invoices, field), total(notes, field)
        summary.append([label, aed(issued), aed(credited), aed(issued - credited)])
    summary.append([])
    summary.append(["Number of invoices", len(invoices)])
    summary.append(["Number of credit notes", len(notes)])
    summary.append([])
    summary.append(["Amounts in AED. Dates are UAE time. Check figures with your tax adviser before filing."])
    summary["A1"].font = Font(bold=True, size=13)
    for cell in summary[3]:
        cell.font = Font(bold=True)

    sheet = book.create_sheet("Invoices")
    sheet.append(["Invoice number", "Date", "Patient", "Type", "Status", "0% supplies",
                  "5% supplies before VAT", "VAT", "Total"])
    for inv, patient in invoices:
        sheet.append([inv.invoice_number, inv.issued_at.astimezone(UAE).date(), patient, inv.type,
                      inv.status, aed(inv.total_zero_rated), aed(inv.total_standard),
                      aed(inv.vat_amount), aed(inv.total)])

    sheet = book.create_sheet("Credit notes")
    sheet.append(["Credit note number", "Date", "Invoice number", "Patient", "Reason",
                  "0% supplies", "5% supplies before VAT", "VAT", "Total"])
    for note, invoice_number, patient in notes:
        sheet.append([note.credit_note_number, note.issued_at.astimezone(UAE).date(), invoice_number,
                      patient, note.reason, aed(note.total_zero_rated), aed(note.total_standard),
                      aed(note.vat_amount), aed(note.total)])

    for ws in book.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.data_type == "f":
                    # A patient named "=HYPERLINK(...)" must stay text, not run as a formula.
                    cell.data_type = "s"
                if isinstance(cell.value, Decimal):
                    cell.number_format = AED_FORMAT
                elif isinstance(cell.value, date):
                    cell.number_format = "dd/mm/yyyy"
        if ws.title != "VAT summary":
            for cell in ws[1]:
                cell.font = Font(bold=True)
        for column in ws.columns:
            width = max(len(str(c.value)) for c in column if c.value is not None) if any(c.value is not None for c in column) else 8
            ws.column_dimensions[column[0].column_letter].width = min(max(width + 2, 10), 50)
    ws = book["VAT summary"]
    ws.column_dimensions["A"].width = 44

    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
