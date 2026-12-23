from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_clinic, get_in_clinic, owner_only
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
from app.db import get_db
from app.pdf import credit_note_pdf, invoice_pdf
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


@router.post("/payments", response_model=PaymentResult, status_code=201)
def record_payment(
    data: PaymentCreate, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    """Record a payment and issue its tax invoice in one step."""
    clinic = lock_clinic(db, clinic.id)
    plan = get_in_clinic(db, TreatmentPlan, clinic, data.treatment_plan_id)
    if plan.status not in ("accepted", "in_progress"):
        raise HTTPException(409, f"Payments can't be taken on a {plan.status} plan; accept it first")
    money = plan_money(db, plan)
    if data.amount > money.balance:
        raise HTTPException(
            422, f"Payment is more than the plan's balance of {money.balance} fils"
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
    return PaymentResult(payment=PaymentOut.model_validate(payment), invoice=invoice_out(db, invoice))


@router.get("/payments", response_model=list[PaymentOut])
def list_payments(
    patient_id: int | None = None,
    clinic: Clinic = Depends(get_clinic),
    db: Session = Depends(get_db),
):
    query = select(Payment).where(Payment.clinic_id == clinic.id)
    if patient_id is not None:
        query = query.where(Payment.patient_id == patient_id)
    return db.scalars(query.order_by(Payment.received_at, Payment.id)).all()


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
    credited = Split(*so_far)
    left = invoice.total - credited.total
    if left <= 0:
        raise HTTPException(409, "This invoice has already been fully credited")
    amount = left if data.amount is None else data.amount
    if amount > left:
        raise HTTPException(422, f"Only {left} fils of this invoice is left to credit")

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
    """What the patient still owes across their plans (cancelled plans don't count)."""
    get_in_clinic(db, Patient, clinic, patient_id)
    plans = db.scalars(
        select(TreatmentPlan).where(
            TreatmentPlan.patient_id == patient_id,
            TreatmentPlan.status.in_(("accepted", "in_progress", "completed")),
        )
    ).all()
    money = [plan_money(db, plan) for plan in plans]
    total = sum(m.total for m in money)
    paid = sum(m.paid for m in money)
    return PatientBalance(patient_id=patient_id, plans_total=total, paid=paid, balance=total - paid)
