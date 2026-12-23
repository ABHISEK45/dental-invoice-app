from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import apply_update, get_clinic, get_in_clinic, owner_only
from app.db import get_db
from app.models import Clinic, Procedure
from app.schemas import ProcedureCreate, ProcedureOut, ProcedureUpdate

router = APIRouter(prefix="/clinics/{clinic_id}/procedures", tags=["procedures"])


@router.get("", response_model=list[ProcedureOut])
def list_procedures(clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)):
    query = select(Procedure).where(Procedure.clinic_id == clinic.id).order_by(Procedure.name)
    return db.scalars(query).all()


@router.post("", response_model=ProcedureOut, status_code=201, dependencies=[Depends(owner_only)])
def create_procedure(
    data: ProcedureCreate, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    procedure = Procedure(clinic_id=clinic.id, **data.model_dump())
    db.add(procedure)
    db.commit()
    db.refresh(procedure)
    return procedure


@router.get("/{procedure_id}", response_model=ProcedureOut)
def read_procedure(
    procedure_id: int, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    return get_in_clinic(db, Procedure, clinic, procedure_id)


@router.patch("/{procedure_id}", response_model=ProcedureOut, dependencies=[Depends(owner_only)])
def update_procedure(
    procedure_id: int,
    data: ProcedureUpdate,
    clinic: Clinic = Depends(get_clinic),
    db: Session = Depends(get_db),
):
    # Plan items copy the price and VAT category, so changing the price list
    # never changes existing plans or invoices.
    procedure = get_in_clinic(db, Procedure, clinic, procedure_id)
    apply_update(procedure, data, required=("name", "default_price", "vat_category"))
    db.commit()
    db.refresh(procedure)
    return procedure
