import re
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_clinic, get_in_clinic, get_member, owner_only
from app.billing import (
    Split,
    lock_clinic,
    now,
    plan_money,
    plans_money,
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


def invoices_out(db: Session, invoices: Sequence[Invoice]) -> list[InvoiceOut]:
    lines: dict[int, list[InvoiceLineOut]] = {invoice.id: [] for invoice in invoices}
    for line in db.scalars(
        select(InvoiceLine).where(InvoiceLine.invoice_id.in_(lines)).order_by(InvoiceLine.id)
    ):
        lines[line.invoice_id].append(InvoiceLineOut.model_validate(line))
    return [InvoiceOut.model_validate({**i.__dict__, "lines": lines[i.id]}) for i in invoices]


def invoice_out(db: Session, invoice: Invoice) -> InvoiceOut:
    db.refresh(invoice)
    return invoices_out(db, [invoice])[0]


def credit_note_out(db: Session, note: CreditNote) -> CreditNoteOut:
    db.refresh(note)
    invoice_number = db.scalar(select(Invoice.invoice_number).where(Invoice.id == note.invoice_id))
    return CreditNoteOut.model_validate({**note.__dict__, "invoice_number": invoice_number})


def issued_to(clinic: Clinic, patient: Patient) -> dict:
    """The names and tax details to keep on the document, as they are today."""
    return {
        "clinic_name": clinic.name,
        "clinic_address": clinic.address,
        "clinic_trn": clinic.trn,
        "patient_name": patient.name,
    }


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
    if data.request_key:
        earlier = db.scalar(
            select(Payment).where(Payment.clinic_id == clinic.id, Payment.request_key == data.request_key)
        )
        if earlier:
            if (earlier.treatment_plan_id, earlier.amount) != (data.treatment_plan_id, data.amount):
                raise HTTPException(
                    409,
                    f"A payment of AED {aed(earlier.amount)} from this form is already recorded. "
                    "Reload the page",
                )
            invoice = db.scalar(select(Invoice).where(Invoice.payment_id == earlier.id))
            recorded_by = db.get(User, earlier.recorded_by_id) if earlier.recorded_by_id else None
            return PaymentResult(payment=payment_out(earlier, recorded_by), invoice=invoice_out(db, invoice))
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
    if data.received_at and data.received_at.year < 2000:
        raise HTTPException(422, "Check the year of the payment date")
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
        request_key=data.request_key,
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
        **issued_to(clinic, db.get(Patient, plan.patient_id)),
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
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0, le=1_000_000),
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
    rows = db.execute(query.order_by(Payment.received_at, Payment.id).limit(limit).offset(offset)).all()
    return [payment_out(payment, user) for payment, user in rows]


# Invoices (read only: an issued invoice is never edited or deleted)


@router.get("/invoices", response_model=list[InvoiceOut])
def list_invoices(
    patient_id: int | None = None,
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0, le=1_000_000),
    newest_first: bool = False,
    clinic: Clinic = Depends(get_clinic),
    db: Session = Depends(get_db),
):
    query = select(Invoice).where(Invoice.clinic_id == clinic.id)
    if patient_id is not None:
        query = query.where(Invoice.patient_id == patient_id)
    query = query.order_by(Invoice.id.desc() if newest_first else Invoice.id)
    return invoices_out(db, db.scalars(query.limit(limit).offset(offset)).all())


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def read_invoice(invoice_id: int, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)):
    return invoice_out(db, get_in_clinic(db, Invoice, clinic, invoice_id))


def pdf_response(content: bytes, number: str) -> Response:
    number = re.sub(r"[^A-Za-z0-9_.-]", "-", number)  # safe as a file name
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
    if data.request_key:
        earlier = db.scalar(
            select(CreditNote).where(
                CreditNote.clinic_id == clinic.id, CreditNote.request_key == data.request_key
            )
        )
        if earlier:
            if earlier.invoice_id != invoice.id or data.amount not in (None, earlier.total):
                raise HTTPException(
                    409,
                    f"A refund of AED {aed(earlier.total)} from this form is already recorded. "
                    "Reload the page",
                )
            return credit_note_out(db, earlier)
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
        request_key=data.request_key,
        **issued_to(clinic, db.get(Patient, invoice.patient_id)),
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
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0, le=1_000_000),
    newest_first: bool = False,
    clinic: Clinic = Depends(get_clinic),
    db: Session = Depends(get_db),
):
    query = (
        select(CreditNote, Invoice.invoice_number)
        .join(Invoice, Invoice.id == CreditNote.invoice_id)
        .where(CreditNote.clinic_id == clinic.id)
    )
    if patient_id is not None:
        query = query.where(Invoice.patient_id == patient_id)
    query = query.order_by(CreditNote.id.desc() if newest_first else CreditNote.id)
    return [
        CreditNoteOut.model_validate({**note.__dict__, "invoice_number": number})
        for note, number in db.execute(query.limit(limit).offset(offset))
    ]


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
    by_plan = plans_money(db, plans)
    money = [(plan, by_plan[plan.id]) for plan in plans]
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
