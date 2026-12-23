"""Database models.

All money is stored as integers in fils (1 AED = 100 fils), never as floats.
Every table except `clinics` has a `clinic_id`, so one deployment serves many clinics.
Choice fields are plain strings with a CHECK constraint, which keeps migrations simple.
"""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

VAT_CATEGORIES = ("zero_rated", "standard")
USER_ROLES = ("owner", "doctor", "receptionist")
PLAN_STATUSES = ("draft", "accepted", "in_progress", "completed", "cancelled")
INSTALMENT_STATUSES = ("due", "paid", "overdue")
PAYMENT_METHODS = ("cash", "card", "bank_transfer")
INVOICE_TYPES = ("simplified", "full")
INVOICE_STATUSES = ("draft", "issued", "credited")


def one_of(column: str, values: tuple[str, ...]) -> CheckConstraint:
    allowed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=f"{column}_valid")


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Clinic(TimestampMixin, Base):
    __tablename__ = "clinics"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    # The logo is small (500 KB at most), so it lives in the database: no file storage to run.
    logo: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    logo_type: Mapped[str | None] = mapped_column(String(20))

    @property
    def has_logo(self) -> bool:
        return self.logo_type is not None
    address: Mapped[str | None] = mapped_column(Text)
    trn: Mapped[str | None] = mapped_column(String(15))
    # How patients reach the clinic; shown on invoices and credit notes.
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(254))
    currency: Mapped[str] = mapped_column(String(3), server_default="AED")
    invoice_prefix: Mapped[str] = mapped_column(String(20), server_default="INV-")
    next_invoice_number: Mapped[int] = mapped_column(Integer, server_default="1")
    credit_note_prefix: Mapped[str] = mapped_column(String(20), server_default="CN-")
    next_credit_note_number: Mapped[int] = mapped_column(Integer, server_default="1")


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        one_of("role", USER_ROLES),
        UniqueConstraint("clinic_id", "email"),
        UniqueConstraint("clinic_id", "auth_user_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id"), index=True)
    email: Mapped[str] = mapped_column(String(320))
    name: Mapped[str | None] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
    # Supabase user id, filled in the first time this person signs in.
    auth_user_id: Mapped[str | None] = mapped_column(String(64), index=True)
    # Staff who leave are switched off rather than deleted, since plans name their doctor.
    active: Mapped[bool] = mapped_column(Boolean, server_default=true())


class Procedure(TimestampMixin, Base):
    __tablename__ = "procedures"
    __table_args__ = (
        one_of("vat_category", VAT_CATEGORIES),
        CheckConstraint("default_price >= 0", name="default_price_not_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    default_price: Mapped[int] = mapped_column(BigInteger)  # fils, before VAT
    vat_category: Mapped[str] = mapped_column(String(20))


class Patient(TimestampMixin, Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(320))


class TreatmentPlan(TimestampMixin, Base):
    __tablename__ = "treatment_plans"
    __table_args__ = (
        one_of("status", PLAN_STATUSES),
        CheckConstraint("discount >= 0", name="discount_not_negative"),
        CheckConstraint("total >= 0", name="total_not_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    doctor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(20), server_default="draft")
    discount: Mapped[int] = mapped_column(BigInteger, server_default="0")  # fils
    total: Mapped[int] = mapped_column(BigInteger, server_default="0")  # fils, VAT included


class PlanItem(TimestampMixin, Base):
    __tablename__ = "plan_items"
    __table_args__ = (
        one_of("vat_category", VAT_CATEGORIES),
        CheckConstraint("price >= 0", name="price_not_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id"), index=True)
    treatment_plan_id: Mapped[int] = mapped_column(
        ForeignKey("treatment_plans.id"), index=True
    )
    procedure_id: Mapped[int] = mapped_column(ForeignKey("procedures.id"))
    tooth_number: Mapped[str | None] = mapped_column(String(10))
    price: Mapped[int] = mapped_column(BigInteger)  # fils, before VAT
    vat_category: Mapped[str] = mapped_column(String(20))
    stage: Mapped[str | None] = mapped_column(String(100))


class Instalment(TimestampMixin, Base):
    __tablename__ = "instalments"
    __table_args__ = (
        one_of("status", INSTALMENT_STATUSES),
        CheckConstraint("amount > 0", name="amount_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id"), index=True)
    treatment_plan_id: Mapped[int] = mapped_column(
        ForeignKey("treatment_plans.id"), index=True
    )
    due_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[int] = mapped_column(BigInteger)  # fils
    status: Mapped[str] = mapped_column(String(20), server_default="due")


class Payment(TimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("clinic_id", "request_key"),
        one_of("method", PAYMENT_METHODS),
        CheckConstraint("amount > 0", name="amount_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    treatment_plan_id: Mapped[int | None] = mapped_column(
        ForeignKey("treatment_plans.id"), index=True
    )
    amount: Mapped[int] = mapped_column(BigInteger)  # fils
    method: Mapped[str] = mapped_column(String(20))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Who recorded it, so the clinic can tell who took the cash.
    recorded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    # Sent by the form, so sending the same payment twice records it once.
    request_key: Mapped[str | None] = mapped_column(String(64))


class IssuedTo:
    """The clinic and patient as they were when the document was issued.

    Copied, so later changes to the clinic or patient never change an issued document.
    """

    clinic_name: Mapped[str | None] = mapped_column(String(200))
    clinic_address: Mapped[str | None] = mapped_column(Text)
    clinic_trn: Mapped[str | None] = mapped_column(String(15))
    patient_name: Mapped[str | None] = mapped_column(String(200))


class Invoice(IssuedTo, TimestampMixin, Base):
    """An issued invoice is never edited or deleted; changes go through a credit note.

    The number is given out only when the invoice is issued, so drafts have none.
    """

    __tablename__ = "invoices"
    __table_args__ = (
        one_of("type", INVOICE_TYPES),
        one_of("status", INVOICE_STATUSES),
        UniqueConstraint("clinic_id", "invoice_number"),
        CheckConstraint(
            "status = 'draft' OR (invoice_number IS NOT NULL AND issued_at IS NOT NULL)",
            name="issued_has_number",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    payment_id: Mapped[int | None] = mapped_column(
        ForeignKey("payments.id"), unique=True
    )
    invoice_number: Mapped[str | None] = mapped_column(String(40))
    type: Mapped[str] = mapped_column(String(20), server_default="simplified")
    status: Mapped[str] = mapped_column(String(20), server_default="draft")
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_zero_rated: Mapped[int] = mapped_column(BigInteger, server_default="0")
    total_standard: Mapped[int] = mapped_column(BigInteger, server_default="0")
    vat_amount: Mapped[int] = mapped_column(BigInteger, server_default="0")
    total: Mapped[int] = mapped_column(BigInteger, server_default="0")
    pdf_path: Mapped[str | None] = mapped_column(String(500))


class InvoiceLine(TimestampMixin, Base):
    __tablename__ = "invoice_lines"
    __table_args__ = (CheckConstraint("vat_rate IN (0, 5)", name="vat_rate_valid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id"), index=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), index=True)
    description: Mapped[str] = mapped_column(String(300))
    amount: Mapped[int] = mapped_column(BigInteger)  # fils, before VAT
    vat_rate: Mapped[int] = mapped_column(Integer)  # percent: 0 or 5
    vat_amount: Mapped[int] = mapped_column(BigInteger)  # fils


class CreditNote(IssuedTo, TimestampMixin, Base):
    __tablename__ = "credit_notes"
    __table_args__ = (
        UniqueConstraint("clinic_id", "credit_note_number"),
        UniqueConstraint("clinic_id", "request_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clinic_id: Mapped[int] = mapped_column(ForeignKey("clinics.id"), index=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), index=True)
    credit_note_number: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text)
    request_key: Mapped[str | None] = mapped_column(String(64))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    total_zero_rated: Mapped[int] = mapped_column(BigInteger, server_default="0")
    total_standard: Mapped[int] = mapped_column(BigInteger, server_default="0")
    vat_amount: Mapped[int] = mapped_column(BigInteger, server_default="0")
    total: Mapped[int] = mapped_column(BigInteger, server_default="0")
    pdf_path: Mapped[str | None] = mapped_column(String(500))
