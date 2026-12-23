from collections.abc import Sequence
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import get_clinic, get_in_clinic
from app.billing import PlanMoney, lock_clinic, plan_money, plans_money, refresh_instalments
from app.db import get_db
from app.models import Clinic, Instalment, Patient, PlanItem, Procedure, TreatmentPlan, User
from app.plans import build_schedule, plan_totals
from app.reports import uae_today
from app.schemas import (
    InstalmentOut,
    PlanCreate,
    PlanItemIn,
    PlanItemOut,
    PlanOut,
    PlanStatusIn,
    PlanUpdate,
    ScheduleIn,
)

router = APIRouter(prefix="/clinics/{clinic_id}/treatment-plans", tags=["treatment plans"])

# Which status a plan can move to from each status.
NEXT_STATUSES = {
    "draft": {"accepted", "cancelled"},
    "accepted": {"in_progress", "cancelled"},
    "in_progress": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


def plans_out(db: Session, plans: Sequence[TreatmentPlan], today: date | None = None) -> list[PlanOut]:
    """Plans with their items, schedule and balance. The number of queries doesn't grow with the plans."""
    today = today or uae_today()
    ids = [plan.id for plan in plans]
    rows_by_plan: dict[int, list] = {plan_id: [] for plan_id in ids}
    for item, name in db.execute(
        select(PlanItem, Procedure.name)
        .join(Procedure, Procedure.id == PlanItem.procedure_id)
        .where(PlanItem.treatment_plan_id.in_(ids))
        .order_by(PlanItem.id)
    ):
        rows_by_plan[item.treatment_plan_id].append((item, name))
    instalments_by_plan: dict[int, list[Instalment]] = {plan_id: [] for plan_id in ids}
    for instalment in db.scalars(
        select(Instalment)
        .where(Instalment.treatment_plan_id.in_(ids))
        .order_by(Instalment.due_date, Instalment.id)
    ):
        instalments_by_plan[instalment.treatment_plan_id].append(instalment)
    money = plans_money(db, plans)
    return [
        one_plan_out(plan, rows_by_plan[plan.id], instalments_by_plan[plan.id], money[plan.id], today)
        for plan in plans
    ]


def plan_out(db: Session, plan: TreatmentPlan, today: date | None = None) -> PlanOut:
    return plans_out(db, [plan], today)[0]


def one_plan_out(
    plan: TreatmentPlan, rows: list, instalments: list[Instalment], money: PlanMoney, today: date
) -> PlanOut:
    lines = plan_totals([(item.price, item.vat_category) for item, _ in rows], plan.discount)
    return PlanOut(
        id=plan.id,
        clinic_id=plan.clinic_id,
        patient_id=plan.patient_id,
        doctor_id=plan.doctor_id,
        status=plan.status,
        subtotal=sum(line.price for line in lines),
        discount=plan.discount,
        vat=sum(line.vat for line in lines),
        total=plan.total,
        paid=money.paid,
        balance=money.balance,
        items=[
            PlanItemOut(
                id=item.id,
                procedure_id=item.procedure_id,
                procedure_name=name,
                tooth_number=item.tooth_number,
                stage=item.stage,
                vat_category=item.vat_category,
                price=line.price,
                discount=line.discount,
                net=line.net,
                vat=line.vat,
                total=line.total,
            )
            for (item, name), line in zip(rows, lines)
        ],
        instalments=[
            InstalmentOut(
                id=i.id,
                due_date=i.due_date,
                amount=i.amount,
                # "overdue" is worked out from the date, so it never goes stale.
                status="overdue" if i.status == "due" and i.due_date < today else i.status,
            )
            for i in instalments
        ],
    )


def check_doctor(db: Session, clinic: Clinic, doctor_id: int | None) -> None:
    if doctor_id is None:
        return
    doctor = get_in_clinic(db, User, clinic, doctor_id)
    if doctor.role not in ("doctor", "owner"):
        raise HTTPException(422, "doctor_id must be a doctor or the owner")


def set_items(
    db: Session, clinic: Clinic, plan: TreatmentPlan, items: list[PlanItemIn], discount: int
) -> None:
    """Replace the plan's items. Price and VAT category are copied from the price
    list, so later price list changes don't change this plan."""
    new_items = []
    for item in items:
        procedure = get_in_clinic(db, Procedure, clinic, item.procedure_id)
        new_items.append(
            PlanItem(
                clinic_id=clinic.id,
                treatment_plan_id=plan.id,
                procedure_id=procedure.id,
                tooth_number=item.tooth_number,
                stage=item.stage,
                price=procedure.default_price if item.price is None else item.price,
                vat_category=procedure.vat_category,
            )
        )
    try:
        lines = plan_totals([(i.price, i.vat_category) for i in new_items], discount)
    except ValueError as error:
        raise HTTPException(422, str(error))

    db.execute(delete(PlanItem).where(PlanItem.treatment_plan_id == plan.id))
    db.add_all(new_items)
    plan.discount = discount
    plan.total = sum(line.total for line in lines)


@router.get("", response_model=list[PlanOut])
def list_plans(
    patient_id: int | None = None,
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0, le=1_000_000),
    clinic: Clinic = Depends(get_clinic),
    db: Session = Depends(get_db),
):
    query = select(TreatmentPlan).where(TreatmentPlan.clinic_id == clinic.id)
    if patient_id is not None:
        query = query.where(TreatmentPlan.patient_id == patient_id)
    return plans_out(db, db.scalars(query.order_by(TreatmentPlan.id).limit(limit).offset(offset)).all())


@router.post("", response_model=PlanOut, status_code=201)
def create_plan(data: PlanCreate, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)):
    get_in_clinic(db, Patient, clinic, data.patient_id)
    check_doctor(db, clinic, data.doctor_id)
    plan = TreatmentPlan(
        clinic_id=clinic.id, patient_id=data.patient_id, doctor_id=data.doctor_id, status="draft"
    )
    db.add(plan)
    db.flush()
    set_items(db, clinic, plan, data.items, data.discount)
    db.commit()
    return plan_out(db, plan)


@router.get("/{plan_id}", response_model=PlanOut)
def read_plan(plan_id: int, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)):
    return plan_out(db, get_in_clinic(db, TreatmentPlan, clinic, plan_id))


@router.patch("/{plan_id}", response_model=PlanOut)
def update_plan(
    plan_id: int, data: PlanUpdate, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    lock_clinic(db, clinic.id)  # one change at a time, and never during a payment
    plan = get_in_clinic(db, TreatmentPlan, clinic, plan_id)
    if plan.status != "draft":
        raise HTTPException(409, "Only a draft plan can be changed")
    changes = data.model_dump(exclude_unset=True)
    if "doctor_id" in changes:
        check_doctor(db, clinic, data.doctor_id)
        plan.doctor_id = data.doctor_id
    if data.items is not None or data.discount is not None:
        if data.items is not None:
            items = data.items
        else:
            current = db.scalars(
                select(PlanItem).where(PlanItem.treatment_plan_id == plan.id).order_by(PlanItem.id)
            ).all()
            items = [
                PlanItemIn(
                    procedure_id=i.procedure_id, price=i.price, tooth_number=i.tooth_number, stage=i.stage
                )
                for i in current
            ]
        set_items(db, clinic, plan, items, plan.discount if data.discount is None else data.discount)
        # The total changed, so any schedule made for the old total no longer fits.
        db.execute(delete(Instalment).where(Instalment.treatment_plan_id == plan.id))
    db.commit()
    return plan_out(db, plan)


@router.post("/{plan_id}/status", response_model=PlanOut)
def change_status(
    plan_id: int, data: PlanStatusIn, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    lock_clinic(db, clinic.id)  # one change at a time, and never during a payment
    plan = get_in_clinic(db, TreatmentPlan, clinic, plan_id)
    if data.status not in NEXT_STATUSES[plan.status]:
        raise HTTPException(409, f"A {plan.status} plan can't be moved to {data.status}")
    if data.status == "completed" and plan_money(db, plan).balance != 0:
        raise HTTPException(409, "A plan can only be completed once it is fully paid")
    if data.status == "cancelled" and plan_money(db, plan).paid != 0:
        raise HTTPException(
            409, "This plan has payments. Refund them with credit notes before cancelling it"
        )
    plan.status = data.status
    db.commit()
    return plan_out(db, plan)


@router.put("/{plan_id}/schedule", response_model=PlanOut)
def set_schedule(
    plan_id: int, data: ScheduleIn, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    """Create the payment schedule (deposit plus instalments), replacing any earlier one.

    Money already paid is applied to the new schedule, earliest instalment first.
    """
    lock_clinic(db, clinic.id)  # one change at a time, and never during a payment
    plan = get_in_clinic(db, TreatmentPlan, clinic, plan_id)
    if plan.status in ("completed", "cancelled"):
        raise HTTPException(409, f"A {plan.status} plan can't get a new schedule")
    try:
        schedule = build_schedule(
            plan.total,
            data.deposit,
            data.deposit_date,
            data.instalments,
            data.first_due_date,
            data.interval_months,
        )
    except ValueError as error:
        raise HTTPException(422, str(error))

    db.execute(delete(Instalment).where(Instalment.treatment_plan_id == plan.id))
    db.add_all(
        Instalment(
            clinic_id=clinic.id, treatment_plan_id=plan.id, due_date=due, amount=amount, status="due"
        )
        for due, amount in schedule
    )
    db.flush()
    refresh_instalments(db, plan, plan_money(db, plan).paid)
    db.commit()
    return plan_out(db, plan)
