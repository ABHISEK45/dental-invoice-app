from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import apply_update, get_clinic
from app.db import get_db
from app.models import Clinic, User
from app.schemas import ClinicCreate, ClinicOut, ClinicUpdate, UserCreate, UserOut

router = APIRouter(prefix="/clinics", tags=["clinics"])


@router.post("", response_model=ClinicOut, status_code=201)
def create_clinic(data: ClinicCreate, db: Session = Depends(get_db)):
    clinic = Clinic(**data.model_dump())
    db.add(clinic)
    db.commit()
    db.refresh(clinic)
    return clinic


@router.get("/{clinic_id}", response_model=ClinicOut)
def read_clinic(clinic: Clinic = Depends(get_clinic)):
    return clinic


@router.patch("/{clinic_id}", response_model=ClinicOut)
def update_clinic(
    data: ClinicUpdate, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    apply_update(clinic, data, required=("name", "invoice_prefix", "credit_note_prefix"))
    db.commit()
    db.refresh(clinic)
    return clinic


@router.get("/{clinic_id}/users", response_model=list[UserOut])
def list_users(clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)):
    return db.scalars(select(User).where(User.clinic_id == clinic.id).order_by(User.id)).all()


@router.post("/{clinic_id}/users", response_model=UserOut, status_code=201)
def create_user(
    data: UserCreate, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    user = User(clinic_id=clinic.id, **data.model_dump())
    user.email = user.email.lower()
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A user with this email already exists in this clinic")
    db.refresh(user)
    return user
