"""Payments, tax invoices and credit notes.

VAT on payments follows the README's pro-rata rule: each payment is split
between the plan's 0% and 5% parts in proportion to their VAT-inclusive value.
All amounts are whole fils.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Clinic, CreditNote, Instalment, Invoice, Payment, PlanItem, TreatmentPlan
from app.plans import plan_totals, round_div

STANDARD_RATE = 5


@dataclass
class Split:
    zero_rated: int  # the 0% part
    standard: int  # the 5% part before VAT
    vat: int

    @property
    def total(self) -> int:
        return self.zero_rated + self.standard + self.vat


def split_payment(
    amount: int,
    plan_total: int,
    plan_zero_total: int,
    plan_vat: int,
    zero_so_far: int,
    vat_so_far: int,
    is_last: bool,
) -> Split:
    """Split one payment into its 0% part, 5% part and VAT.

    The 0% part is rounded and the 5% part is what is left, so the parts add
    up to the payment exactly. The payment that clears the plan takes whatever
    0% value and VAT are left, so the plan's totals match to the fils.
    """
    if is_last:
        zero = plan_zero_total - zero_so_far
    else:
        zero = round_div(amount * plan_zero_total, plan_total) if plan_total else 0
    zero = min(max(zero, 0), amount)
    standard_gross = amount - zero
    if is_last:
        vat = plan_vat - vat_so_far
    else:
        vat = round_div(standard_gross * STANDARD_RATE, 100 + STANDARD_RATE)
    vat = min(max(vat, 0), standard_gross)
    return Split(zero_rated=zero, standard=standard_gross - vat, vat=vat)


def split_credit(
    amount: int, invoice: Split, credited_so_far: Split
) -> Split:
    """Split a refund the same way as the invoice it credits.

    Crediting whatever is left of an invoice reverses exactly its remaining
    0% value and VAT.
    """
    remaining = Split(
        invoice.zero_rated - credited_so_far.zero_rated,
        invoice.standard - credited_so_far.standard,
        invoice.vat - credited_so_far.vat,
    )
    if amount == remaining.total:
        return remaining
    zero = round_div(amount * invoice.zero_rated, invoice.total) if invoice.total else 0
    zero = min(zero, remaining.zero_rated, amount)
    standard_gross = amount - zero
    vat = min(round_div(standard_gross * STANDARD_RATE, 100 + STANDARD_RATE), remaining.vat)
    return Split(zero_rated=zero, standard=standard_gross - vat, vat=vat)


# Database helpers


@dataclass
class PlanMoney:
    total: int
    zero_rated_total: int  # VAT-inclusive value of the 0% items (which is just their price)
    vat: int
    paid: int  # payments minus refunds
    zero_rated_invoiced: int  # net of credit notes
    vat_invoiced: int  # net of credit notes

    @property
    def balance(self) -> int:
        return self.total - self.paid


def plans_money(db: Session, plans: Sequence[TreatmentPlan]) -> dict[int, PlanMoney]:
    """The money on many plans at once, by plan id, in three queries however many plans there are."""
    if not plans:
        return {}
    ids = [plan.id for plan in plans]
    items: dict[int, list[PlanItem]] = {plan_id: [] for plan_id in ids}
    for item in db.scalars(
        select(PlanItem).where(PlanItem.treatment_plan_id.in_(ids)).order_by(PlanItem.id)
    ):
        items[item.treatment_plan_id].append(item)

    invoiced = db.execute(
        select(
            Payment.treatment_plan_id,
            func.sum(Invoice.total),
            func.sum(Invoice.total_zero_rated),
            func.sum(Invoice.vat_amount),
        )
        .join(Payment, Payment.id == Invoice.payment_id)
        .where(Payment.treatment_plan_id.in_(ids), Invoice.status != "draft")
        .group_by(Payment.treatment_plan_id)
    )
    credited = db.execute(
        select(
            Payment.treatment_plan_id,
            func.sum(CreditNote.total),
            func.sum(CreditNote.total_zero_rated),
            func.sum(CreditNote.vat_amount),
        )
        .join(Invoice, Invoice.id == CreditNote.invoice_id)
        .join(Payment, Payment.id == Invoice.payment_id)
        .where(Payment.treatment_plan_id.in_(ids))
        .group_by(Payment.treatment_plan_id)
    )
    # Postgres sums bigints as numeric, which arrives as Decimal: turn it back into whole fils.
    plus = {plan_id: [int(s) for s in sums] for plan_id, *sums in invoiced}
    minus = {plan_id: [int(s) for s in sums] for plan_id, *sums in credited}

    result = {}
    for plan in plans:
        lines = plan_totals([(i.price, i.vat_category) for i in items[plan.id]], plan.discount)
        paid, zero_rated, vat = (
            a - b for a, b in zip(plus.get(plan.id, (0, 0, 0)), minus.get(plan.id, (0, 0, 0)))
        )
        result[plan.id] = PlanMoney(
            total=plan.total,
            zero_rated_total=sum(
                line.total for line, i in zip(lines, items[plan.id]) if i.vat_category == "zero_rated"
            ),
            vat=sum(line.vat for line in lines),
            paid=paid,
            zero_rated_invoiced=zero_rated,
            vat_invoiced=vat,
        )
    return result


def plan_money(db: Session, plan: TreatmentPlan) -> PlanMoney:
    return plans_money(db, [plan])[plan.id]


def refresh_instalments(db: Session, plan: TreatmentPlan, paid: int) -> None:
    """Mark instalments paid, earliest first, while the money paid covers them."""
    instalments = db.scalars(
        select(Instalment)
        .where(Instalment.treatment_plan_id == plan.id)
        .order_by(Instalment.due_date, Instalment.id)
    ).all()
    covered = 0
    for instalment in instalments:
        covered += instalment.amount
        instalment.status = "paid" if paid >= covered else "due"


def lock_clinic(db: Session, clinic_id: int) -> Clinic:
    """Lock the clinic row until the transaction ends, and re-read it.

    Call this first, before reading balances or inserting anything: billing for
    one clinic then happens one transaction at a time, so two receptionists
    can't take the same number or both take the plan's last payment. (Taking
    the lock after inserting a payment deadlocks, because the insert already
    holds a weaker lock on the clinic row through its foreign key.)
    """
    return db.execute(
        select(Clinic)
        .where(Clinic.id == clinic_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one()


def take_number(clinic: Clinic, kind: str) -> str:
    """Give out the clinic's next invoice or credit note number.

    The clinic must be locked with lock_clinic. Numbers are only taken when a
    document is issued, so there are no gaps.
    """
    if kind == "invoice":
        number = f"{clinic.invoice_prefix}{clinic.next_invoice_number:05d}"
        clinic.next_invoice_number += 1
    else:
        number = f"{clinic.credit_note_prefix}{clinic.next_credit_note_number:05d}"
        clinic.next_credit_note_number += 1
    return number


def now() -> datetime:
    return datetime.now(timezone.utc)
