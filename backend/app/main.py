from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api import billing, clinics, patients, plans, procedures, reports
from app.config import settings
from app.db import get_db

app = FastAPI(title="Dental Invoice App")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(clinics.router)
app.include_router(procedures.router)
app.include_router(patients.router)
app.include_router(plans.router)
app.include_router(billing.router)
app.include_router(billing.public)
app.include_router(reports.router)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
