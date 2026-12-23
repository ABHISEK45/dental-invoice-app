import csv
import io
import itertools
import re

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import case, func, insert, or_, select
from sqlalchemy.orm import Session

from app.api.deps import apply_update, get_clinic, get_in_clinic
from app.billing import lock_clinic
from app.db import get_db
from app.models import Clinic, Patient
from app.schemas import (
    ImportError_,
    PatientCreate,
    PatientImportResult,
    PatientOut,
    PatientUpdate,
    clean_text,
)

router = APIRouter(prefix="/clinics/{clinic_id}/patients", tags=["patients"])

MAX_CSV_BYTES = 5 * 1024 * 1024
MAX_CSV_ROWS = 20_000
email_adapter = TypeAdapter(EmailStr)
PHONE_QUERY = re.compile(r"^[\d\s+()-]{3,}$")


def phone_key(phone: str | None) -> str | None:
    """Digits only, in international form, so '050 123 4567' matches '+971501234567'."""
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0"):
        digits = "971" + digits[1:]
    return digits or None


@router.get("", response_model=list[PatientOut])
def list_patients(
    q: str | None = Query(None, max_length=200),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=1_000_000),
    clinic: Clinic = Depends(get_clinic),
    db: Session = Depends(get_db),
):
    query = select(Patient).where(Patient.clinic_id == clinic.id)
    q = clean_text(q or "").strip()
    if q:
        # Escape LIKE wildcards so "%" or "_" are searched for as typed.
        like = "%" + re.sub(r"([\\%_])", r"\\\1", q) + "%"
        matches = [Patient.name.ilike(like), Patient.phone.ilike(like), Patient.email.ilike(like)]
        if PHONE_QUERY.match(q) and (key := phone_key(q)):
            # "050 123 4567" finds "+971501234567": compare digits in international form.
            digits = func.regexp_replace(Patient.phone, r"\D", "", "g")
            international = case(
                (digits.startswith("00"), func.substr(digits, 3)),
                (digits.startswith("0"), func.concat("971", func.substr(digits, 2))),
                else_=digits,
            )
            matches.append(international.contains(key, autoescape=True))
        query = query.where(or_(*matches))
    query = query.order_by(Patient.name, Patient.id).limit(limit).offset(offset)
    return db.scalars(query).all()


@router.post("", response_model=PatientOut, status_code=201)
def create_patient(
    data: PatientCreate, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    patient = Patient(clinic_id=clinic.id, **data.model_dump())
    db.add(patient)
    db.commit()
    db.refresh(patient)
    return patient


@router.get("/{patient_id}", response_model=PatientOut)
def read_patient(
    patient_id: int, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    return get_in_clinic(db, Patient, clinic, patient_id)


@router.patch("/{patient_id}", response_model=PatientOut)
def update_patient(
    patient_id: int,
    data: PatientUpdate,
    clinic: Clinic = Depends(get_clinic),
    db: Session = Depends(get_db),
):
    patient = get_in_clinic(db, Patient, clinic, patient_id)
    apply_update(patient, data, required=("name",))
    db.commit()
    db.refresh(patient)
    return patient


@router.post("/import", response_model=PatientImportResult)
def import_patients(
    file: UploadFile, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    """Import patients from a CSV with a header row: name, phone, email.

    Header names are case-insensitive and only `name` is required. A row whose
    phone or email matches an existing patient (or an earlier row) is skipped.
    Bad rows are reported and the good rows are still imported.
    """
    raw = file.file.read(MAX_CSV_BYTES + 1)
    if len(raw) > MAX_CSV_BYTES:
        raise HTTPException(413, "CSV file is larger than 5 MB")
    try:
        text = clean_text(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        raise HTTPException(400, "CSV file must be UTF-8 (in Excel: Save As > CSV UTF-8)")

    # Excel in some languages saves CSV with ";" between columns.
    first_line = text.split("\n", 1)[0]
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(text, newline=None), delimiter=delimiter)
    try:
        rows = list(itertools.islice(reader, MAX_CSV_ROWS + 1))
    except csv.Error:
        raise HTTPException(400, "This CSV file can't be read. Save it again from Excel as CSV UTF-8")
    if len(rows) > MAX_CSV_ROWS:
        raise HTTPException(413, f"Import {MAX_CSV_ROWS:,} patients at a time at most")
    headers = {(h or "").strip().lower(): h for h in reader.fieldnames or []}
    if "name" not in headers:
        raise HTTPException(400, "CSV needs a header row with a 'name' column")

    lock_clinic(db, clinic.id)  # so a double click doesn't add everyone twice
    existing = db.execute(
        select(Patient.phone, Patient.email).where(Patient.clinic_id == clinic.id)
    ).all()
    seen_phones = {phone_key(p) for p, _ in existing} - {None}
    seen_emails = {e.lower() for _, e in existing if e}

    new, skipped, errors = [], 0, []
    for row_number, row in enumerate(rows, start=2):  # row 1 is the header
        def cell(column: str) -> str | None:
            value = (row.get(headers.get(column, ""), "") or "").strip()
            return value or None

        name, phone, email = cell("name"), cell("phone"), cell("email")
        if not (name or phone or email):
            continue  # blank line
        if not name:
            errors.append(ImportError_(row=row_number, error="Name is missing"))
            continue
        if len(name) > 200 or (phone and len(phone) > 30):
            errors.append(ImportError_(row=row_number, error="Name or phone is too long"))
            continue
        if email:
            try:
                email = email_adapter.validate_python(email)
            except ValidationError:
                errors.append(ImportError_(row=row_number, error=f"Invalid email: {email}"))
                continue

        key = phone_key(phone)
        if (key and key in seen_phones) or (email and email.lower() in seen_emails):
            skipped += 1
            continue
        if key:
            seen_phones.add(key)
        if email:
            seen_emails.add(email.lower())
        new.append({"clinic_id": clinic.id, "name": name, "phone": phone, "email": email})

    if new:
        db.execute(insert(Patient), new)
    db.commit()
    return PatientImportResult(created=len(new), skipped_duplicates=skipped, errors=errors)
