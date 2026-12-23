from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_clinic, owner_only
from app.db import get_db
from app.models import Clinic
from app.reports import accountant_export, dashboard, uae_today

router = APIRouter(prefix="/clinics/{clinic_id}", tags=["reports"])


class OverdueOut(BaseModel):
    patient_id: int
    patient_name: str
    phone: str | None
    plan_id: int
    overdue_amount: int
    oldest_due_date: date


class DashboardOut(BaseModel):
    today: date
    collected_today: int
    collected_this_month: int
    pending_dues: int
    overdue_total: int
    overdue: list[OverdueOut]


@router.get("/dashboard", response_model=DashboardOut)
def read_dashboard(clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)):
    """Money collected (after refunds) today and this month, what is still owed, and who is late."""
    data = dashboard(db, clinic.id)
    data["overdue"] = [OverdueOut(**vars(o)) for o in data["overdue"]]
    return data


@router.get("/exports/accountant", dependencies=[Depends(owner_only)])
def download_accountant_export(
    month: str | None = None, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    """Excel file for one month (`?month=2027-01`, default this month)."""
    try:
        first = date.fromisoformat(f"{month}-01") if month else uae_today().replace(day=1)
        if not 2000 <= first.year <= 2100:
            raise ValueError
    except ValueError:
        raise HTTPException(422, "month must look like 2027-01")
    content = accountant_export(db, clinic.id, first)
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="vat-{first:%Y-%m}.xlsx"'},
    )
