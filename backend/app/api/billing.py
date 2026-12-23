from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_clinic, get_in_clinic, get_member, owner_only
from app.billing import (
    Split,
    lock_clinic,
    now,
    plan_money,
    refresh_instalments,
    split_credit,
    split_payment,
    take_number,
)
from app import sharing
from app.api.patients import phone_key
from app.config import settings
from app.db import get_db
from app.pdf import aed, credit_note_pdf, invoice_pdf
from app.models import (
    Clinic,
    CreditNote,
    Invoice,
    InvoiceLine,
    Patient,
    Payment,
    PlanItem,
    Procedure,
    TreatmentPlan,
    User,
)
from app.schemas import (
    CreditNoteCreate,
    CreditNoteOut,
    InvoiceLineOut,
    InvoiceOut,
    PatientBalance,
    PaymentCreate,
    PaymentOut,
    PaymentResult,
    ShareLink,
)

router = APIRouter(prefix="/clinics/{clinic_id}", tags=["billing"])


def invoice_out(db: Session, invoice: Invoice) -> InvoiceOut:
    out = InvoiceOut.model_validate(invoice)
    lines = db.scalars(
        select(InvoiceLine).where(InvoiceLine.invoice_id == invoice.id).order_by(InvoiceLine.id)
    )
    out.lines = [InvoiceLineOut.model_validate(line) for line in lines]
    return out


def credit_note_out(db: Session, note: CreditNote) -> CreditNoteOut:
    invoice_number = db.scalar(select(Invoice.invoice_number).where(Invoice.id == note.invoice_id))
    return CreditNoteOut.model_validate({**note.__dict__, "invoice_number": invoice_number})


def line_description(db: Session, plan: TreatmentPlan, vat_category: str) -> str:
    rows = db.execute(
        select(Procedure.name, PlanItem.tooth_number)
        .join(Procedure, Procedure.id == PlanItem.procedure_id)
        .where(PlanItem.treatment_plan_id == plan.id, PlanItem.vat_category == vat_category)
        .order_by(PlanItem.id)
    ).all()
    names = ", ".join(f"{name} ({tooth})" if tooth else name for name, tooth in rows)
    return f"Payment towards treatment plan {plan.id}: {names}"[:300]


# Payments


def payment_out(payment: Payment, user: User | None) -> PaymentOut:
    out = PaymentOut.model_validate(payment)
    out.recorded_by = (user.name or user.email) if user else None
    return out


@router.post("/payments", response_model=PaymentResult, status_code=201)
def record_payment(
    data: PaymentCreate,
    clinic: Clinic = Depends(get_clinic),
    member: User = Depends(get_member),
    db: Session = Depends(get_db),
):
    """Record a payment and issue its tax invoice in one step."""
    clinic = lock_clinic(db, clinic.id)
    if not (clinic.trn and (clinic.address or "").strip()):
        # A tax invoice must show the clinic's TRN and address (UAE VAT rules).
        raise HTTPException(
            409, "Add the clinic's TRN and address in Clinic settings before taking payments"
        )
    plan = get_in_clinic(db, TreatmentPlan, clinic, data.treatment_plan_id)
    if plan.status not in ("accepted", "in_progress"):
        raise HTTPException(409, f"Payments can't be taken on a {plan.status} plan; accept it first")
    if data.received_at and data.received_at > now() + timedelta(days=1):
        raise HTTPException(422, "The payment date can't be in the future")
    money = plan_money(db, plan)
    if data.amount > money.balance:
        raise HTTPException(
            422, f"Payment is more than the plan's balance of AED {aed(money.balance)}"
        )

    split = split_payment(
        amount=data.amount,
        plan_total=money.total,
        plan_zero_total=money.zero_rated_total,
        plan_vat=money.vat,
        zero_so_far=money.zero_rated_invoiced,
        vat_so_far=money.vat_invoiced,
        is_last=data.amount == money.balance,
    )

    payment = Payment(
        clinic_id=clinic.id,
        patient_id=plan.patient_id,
        treatment_plan_id=plan.id,
        amount=data.amount,
        method=data.method,
        received_at=data.received_at or now(),
        recorded_by_id=member.id,
    )
    db.add(payment)
    db.flush()

    invoice = Invoice(
        clinic_id=clinic.id,
        patient_id=plan.patient_id,
        payment_id=payment.id,
        invoice_number=take_number(clinic, "invoice"),
        type="simplified",
        status="issued",
        issued_at=now(),
        total_zero_rated=split.zero_rated,
        total_standard=split.standard,
        vat_amount=split.vat,
        total=split.total,
    )
    db.add(invoice)
    db.flush()
    if split.zero_rated:
        db.add(
            InvoiceLine(
                clinic_id=clinic.id,
                invoice_id=invoice.id,
                description=line_description(db, plan, "zero_rated"),
                amount=split.zero_rated,
                vat_rate=0,
                vat_amount=0,
            )
        )
    if split.standard or split.vat:
        db.add(
            InvoiceLine(
                clinic_id=clinic.id,
                invoice_id=invoice.id,
                description=line_description(db, plan, "standard"),
                amount=split.standard,
                vat_rate=5,
                vat_amount=split.vat,
            )
        )

    if plan.status == "accepted":
        plan.status = "in_progress"
    refresh_instalments(db, plan, money.paid + data.amount)
    db.commit()
    return PaymentResult(payment=payment_out(payment, member), invoice=invoice_out(db, invoice))


@router.get("/payments", response_model=list[PaymentOut])
def list_payments(
    patient_id: int | None = None,
    clinic: Clinic = Depends(get_clinic),
    db: Session = Depends(get_db),
):
    query = (
        select(Payment, User)
        .outerjoin(User, User.id == Payment.recorded_by_id)
        .where(Payment.clinic_id == clinic.id)
    )
    if patient_id is not None:
        query = query.where(Payment.patient_id == patient_id)
    rows = db.execute(query.order_by(Payment.received_at, Payment.id)).all()
    return [payment_out(payment, user) for payment, user in rows]


# Invoices (read only: an issued invoice is never edited or deleted)


@router.get("/invoices", response_model=list[InvoiceOut])
def list_invoices(
    patient_id: int | None = None,
    clinic: Clinic = Depends(get_clinic),
    db: Session = Depends(get_db),
):
    query = select(Invoice).where(Invoice.clinic_id == clinic.id)
    if patient_id is not None:
        query = query.where(Invoice.patient_id == patient_id)
    return [invoice_out(db, i) for i in db.scalars(query.order_by(Invoice.id))]


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def read_invoice(invoice_id: int, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)):
    return invoice_out(db, get_in_clinic(db, Invoice, clinic, invoice_id))


def pdf_response(content: bytes, number: str) -> Response:
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{number}.pdf"'},
    )


@router.get("/invoices/{invoice_id}/pdf")
def read_invoice_pdf(
    invoice_id: int, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    invoice = get_in_clinic(db, Invoice, clinic, invoice_id)
    if invoice.status == "draft":
        raise HTTPException(409, "A draft has no PDF")
    return pdf_response(invoice_pdf(db, invoice), invoice.invoice_number)


# Credit notes


@router.post(
    "/invoices/{invoice_id}/credit-notes",
    response_model=CreditNoteOut,
    status_code=201,
    dependencies=[Depends(owner_only)],
)
def issue_credit_note(
    invoice_id: int,
    data: CreditNoteCreate,
    clinic: Clinic = Depends(get_clinic),
    db: Session = Depends(get_db),
):
    """Refund all or part of an invoice with a tax credit note that references it."""
    clinic = lock_clinic(db, clinic.id)
    invoice = get_in_clinic(db, Invoice, clinic, invoice_id)
    if invoice.status == "draft":
        raise HTTPException(409, "Only an issued invoice can be credited")
    so_far = db.execute(
        select(
            func.coalesce(func.sum(CreditNote.total_zero_rated), 0),
            func.coalesce(func.sum(CreditNote.total_standard), 0),
            func.coalesce(func.sum(CreditNote.vat_amount), 0),
        ).where(CreditNote.invoice_id == invoice.id)
    ).one()
    credited = Split(*(int(v) for v in so_far))
    left = invoice.total - credited.total
    if left <= 0:
        raise HTTPException(409, "This invoice has already been fully credited")
    amount = left if data.amount is None else data.amount
    if amount > left:
        raise HTTPException(422, f"Only AED {aed(left)} of this invoice is left to refund")

    split = split_credit(
        amount,
        Split(invoice.total_zero_rated, invoice.total_standard, invoice.vat_amount),
        credited,
    )
    note = CreditNote(
        clinic_id=clinic.id,
        invoice_id=invoice.id,
        credit_note_number=take_number(clinic, "credit_note"),
        reason=data.reason,
        issued_at=now(),
        total_zero_rated=split.zero_rated,
        total_standard=split.standard,
        vat_amount=split.vat,
        total=split.total,
    )
    db.add(note)
    if amount == left:
        invoice.status = "credited"
    db.flush()

    payment = db.get(Payment, invoice.payment_id) if invoice.payment_id else None
    if payment and payment.treatment_plan_id:
        plan = db.get(TreatmentPlan, payment.treatment_plan_id)
        refresh_instalments(db, plan, plan_money(db, plan).paid)
    db.commit()
    return credit_note_out(db, note)


@router.get("/credit-notes", response_model=list[CreditNoteOut])
def list_credit_notes(
    patient_id: int | None = None,
    clinic: Clinic = Depends(get_clinic),
    db: Session = Depends(get_db),
):
    query = (
        select(CreditNote)
        .join(Invoice, Invoice.id == CreditNote.invoice_id)
        .where(CreditNote.clinic_id == clinic.id)
    )
    if patient_id is not None:
        query = query.where(Invoice.patient_id == patient_id)
    return [credit_note_out(db, n) for n in db.scalars(query.order_by(CreditNote.id))]


@router.get("/credit-notes/{credit_note_id}", response_model=CreditNoteOut)
def read_credit_note(
    credit_note_id: int, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    return credit_note_out(db, get_in_clinic(db, CreditNote, clinic, credit_note_id))


@router.get("/credit-notes/{credit_note_id}/pdf")
def read_credit_note_pdf(
    credit_note_id: int, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    note = get_in_clinic(db, CreditNote, clinic, credit_note_id)
    return pdf_response(credit_note_pdf(db, note), note.credit_note_number)


# Balance


@router.get("/patients/{patient_id}/balance", response_model=PatientBalance)
def patient_balance(
    patient_id: int, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    """What the patient still owes across their plans.

    Cancelled plans don't count. A completed plan owes nothing, even after a
    goodwill refund on it.
    """
    get_in_clinic(db, Patient, clinic, patient_id)
    plans = db.scalars(
        select(TreatmentPlan).where(
            TreatmentPlan.patient_id == patient_id,
            TreatmentPlan.status.in_(("accepted", "in_progress", "completed")),
        )
    ).all()
    money = [(plan, plan_money(db, plan)) for plan in plans]
    return PatientBalance(
        patient_id=patient_id,
        plans_total=sum(m.total for _, m in money),
        paid=sum(m.paid for _, m in money),
        balance=sum(m.balance for plan, m in money if plan.status != "completed"),
    )


# Sharing by WhatsApp

public = APIRouter(tags=["shared links"])


def whatsapp_link(phone: str | None, text: str) -> str:
    """A wa.me link that opens WhatsApp with the message ready to send."""
    number = phone_key(phone)
    return f"https://wa.me/{number or ''}?text={quote(text)}"


@router.post("/{kind}/{doc_id}/share", response_model=ShareLink)
def share_document(
    kind: str,
    doc_id: int,
    request: Request,
    clinic: Clinic = Depends(get_clinic),
    db: Session = Depends(get_db),
):
    """Make a 30-day link to this invoice or credit note's PDF, and a WhatsApp message with it."""
    if kind not in sharing.KINDS:
        raise HTTPException(404, "Not found")
    if not settings.share_secret:
        raise HTTPException(503, "Sharing isn't set up: SHARE_SECRET is missing")
    if kind == "invoices":
        doc = get_in_clinic(db, Invoice, clinic, doc_id)
        if doc.status == "draft":
            raise HTTPException(409, "A draft can't be shared")
        patient = db.get(Patient, doc.patient_id)
        number, what = doc.invoice_number, "tax invoice"
    else:
        doc = get_in_clinic(db, CreditNote, clinic, doc_id)
        patient = db.get(Patient, db.get(Invoice, doc.invoice_id).patient_id)
        number, what = doc.credit_note_number, "tax credit note"

    token, expires = sharing.make_token(kind, doc.id)
    base = (settings.public_api_url or str(request.base_url)).rstrip("/")
    url = f"{base}/shared/{kind}/{token}"
    text = (
        f"Hello {patient.name}, here is your {what} {number} from {clinic.name} "
        f"for AED {doc.total / 100:,.2f}: {url}"
    )
    return ShareLink(
        url=url,
        whatsapp_url=whatsapp_link(patient.phone, text),
        expires_at=datetime.fromtimestamp(expires, timezone.utc),
    )


@public.get("/shared/{kind}/{token}")
def shared_pdf(kind: str, token: str, db: Session = Depends(get_db)):
    """The PDF behind a shared link. No sign-in: the signed link is the permission."""
    try:
        doc_id = sharing.read_token(kind, token)
    except sharing.InvalidLink:
        raise HTTPException(404, "This link is invalid or has expired. Ask the clinic for a new one.")
    if kind == "invoices":
        invoice = db.get(Invoice, doc_id)
        if invoice is None:
            raise HTTPException(404, "Not found")
        return pdf_response(invoice_pdf(db, invoice), invoice.invoice_number)
    note = db.get(CreditNote, doc_id)
    if note is None:
        raise HTTPException(404, "Not found")
    return pdf_response(credit_note_pdf(db, note), note.credit_note_number)
