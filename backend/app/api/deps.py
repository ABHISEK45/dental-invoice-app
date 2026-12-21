from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Clinic

# Until auth arrives, the clinic comes from the URL. Later it will come from the
# signed-in user, and these routes will check that the user belongs to the clinic.


def get_clinic(clinic_id: int, db: Session = Depends(get_db)) -> Clinic:
    clinic = db.get(Clinic, clinic_id)
    if clinic is None:
        raise HTTPException(404, "Clinic not found")
    return clinic


def get_in_clinic(db: Session, model, clinic: Clinic, obj_id: int):
    obj = db.get(model, obj_id)
    if obj is None or obj.clinic_id != clinic.id:
        raise HTTPException(404, f"{model.__name__} not found")
    return obj


def apply_update(obj, data, required: tuple[str, ...]) -> None:
    """Copy the fields the client sent. Required fields can't be cleared with null."""
    changes = data.model_dump(exclude_unset=True)
    cleared = [f for f in required if f in changes and changes[f] is None]
    if cleared:
        raise HTTPException(422, f"These fields can't be empty: {', '.join(cleared)}")
    for field, value in changes.items():
        setattr(obj, field, value)
