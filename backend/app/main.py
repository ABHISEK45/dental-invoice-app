from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DataError
from sqlalchemy.orm import Session

from app.api import billing, clinics, patients, plans, procedures, reports
from app.config import settings
from app.db import get_db
from app.guard import Guard

app = FastAPI(title="Dental Invoice App")
app.add_middleware(Guard)  # added first, so its answers still get the CORS headers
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


@app.exception_handler(DataError)
def value_the_database_refuses(request: Request, error: DataError):
    """For example an id too big to exist, or a search holding a zero byte."""
    return JSONResponse({"detail": "That value isn't valid"}, status_code=422)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
