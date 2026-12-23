from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api import billing, clinics, patients, plans, procedures
from app.db import get_db

app = FastAPI(title="Dental Invoice App")
app.include_router(clinics.router)
app.include_router(procedures.router)
app.include_router(patients.router)
app.include_router(plans.router)
app.include_router(billing.router)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
