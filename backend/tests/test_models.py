from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Clinic, Invoice, Patient, Procedure


def make_clinic_and_patient(db):
    clinic = Clinic(name="Smile Dental", trn="100000000000003")
    db.add(clinic)
    db.flush()
    patient = Patient(clinic_id=clinic.id, name="Test Patient")
    db.add(patient)
    db.flush()
    return clinic, patient


def test_clinic_defaults(db):
    clinic, _ = make_clinic_and_patient(db)
    db.refresh(clinic)
    assert clinic.currency == "AED"
    assert clinic.next_invoice_number == 1
    assert clinic.next_credit_note_number == 1


def test_procedure_vat_category_must_be_known(db):
    clinic, _ = make_clinic_and_patient(db)
    db.add(Procedure(clinic_id=clinic.id, name="Scaling", default_price=30000, vat_category="exempt"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_money_cannot_be_negative(db):
    clinic, _ = make_clinic_and_patient(db)
    db.add(Procedure(clinic_id=clinic.id, name="Implant", default_price=-1, vat_category="zero_rated"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_draft_invoices_have_no_number(db):
    clinic, patient = make_clinic_and_patient(db)
    db.add_all([Invoice(clinic_id=clinic.id, patient_id=patient.id) for _ in range(2)])
    db.flush()


def test_issued_invoice_needs_a_number(db):
    clinic, patient = make_clinic_and_patient(db)
    db.add(Invoice(clinic_id=clinic.id, patient_id=patient.id, status="issued"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_invoice_number_unique_per_clinic(db):
    clinic, patient = make_clinic_and_patient(db)
    now = datetime.now(timezone.utc)
    for _ in range(2):
        db.add(
            Invoice(
                clinic_id=clinic.id,
                patient_id=patient.id,
                status="issued",
                invoice_number="INV-1",
                issued_at=now,
            )
        )
    with pytest.raises(IntegrityError):
        db.flush()


def test_same_invoice_number_allowed_in_another_clinic(db):
    now = datetime.now(timezone.utc)
    for _ in range(2):
        clinic, patient = make_clinic_and_patient(db)
        db.add(
            Invoice(
                clinic_id=clinic.id,
                patient_id=patient.id,
                status="issued",
                invoice_number="INV-1",
                issued_at=now,
            )
        )
    db.flush()
