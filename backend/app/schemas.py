"""Request and response shapes. Money is always whole fils (1 AED = 100 fils)."""

import re
from datetime import date, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

VatCategory = Literal["zero_rated", "standard"]
Role = Literal["owner", "doctor", "receptionist"]
TRN_PATTERN = r"^\d{15}$"  # 15-digit UAE Tax Registration Number


# 100 million AED. Far above any dental bill, and keeps sums well inside the database's limits.
MAX_FILS = 10_000_000_000
Fils = Annotated[int, Field(ge=0, le=MAX_FILS)]
PositiveFils = Annotated[int, Field(gt=0, le=MAX_FILS)]


CONTROL_CHARACTERS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff\ufffe\uffff]")


def clean_text(text: str) -> str:
    return CONTROL_CHARACTERS.sub("", text)


# Prefixes go into file names, so only plain letters, numbers and - / _ . are allowed.
Prefix = Annotated[str, Field(max_length=20, pattern=r"^[A-Za-z0-9/_.-]*$")]
# One form can be sent twice (a double click, or a retry after the connection dropped).
# The second one with the same key returns the first result.
RequestKey = Annotated[str, Field(min_length=8, max_length=64)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class In(BaseModel):
    """Request bodies: spaces around text are trimmed, so "   " counts as empty.

    Invisible control characters are removed: the database and Excel refuse them.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def remove_control_characters(cls, value):
        return clean_text(value) if isinstance(value, str) else value


# Clinics


class ClinicCreate(In):
    name: str = Field(min_length=1, max_length=200)
    address: str | None = Field(None, max_length=500)
    trn: str | None = Field(None, pattern=TRN_PATTERN)
    phone: str | None = Field(None, max_length=30)
    email: str | None = Field(None, max_length=254)
    # The person setting the clinic up; shown in the app and on the doctor list.
    owner_name: str | None = Field(None, max_length=200, exclude=True)
    invoice_prefix: Prefix = "INV-"
    credit_note_prefix: Prefix = "CN-"


class ClinicUpdate(In):
    name: str | None = Field(None, min_length=1, max_length=200)
    address: str | None = Field(None, max_length=500)
    trn: str | None = Field(None, pattern=TRN_PATTERN)
    phone: str | None = Field(None, max_length=30)
    email: str | None = Field(None, max_length=254)
    invoice_prefix: Prefix | None = None
    credit_note_prefix: Prefix | None = None


class ClinicOut(ORM):
    id: int
    name: str
    address: str | None
    trn: str | None
    phone: str | None
    email: str | None
    has_logo: bool = False
    currency: str
    invoice_prefix: str
    next_invoice_number: int
    credit_note_prefix: str
    next_credit_note_number: int


# Users (doctors and staff)


class UserCreate(In):
    email: EmailStr
    name: str | None = Field(None, max_length=200)
    role: Role


class UserUpdate(In):
    name: str | None = Field(None, max_length=200)
    role: Role | None = None
    active: bool | None = None


class UserOut(ORM):
    id: int
    clinic_id: int
    email: str
    name: str | None
    role: Role
    active: bool
    signed_in: bool = Field(description="Has signed in at least once")


class Membership(BaseModel):
    clinic_id: int
    clinic_name: str
    role: Role
    user_id: int
    name: str | None = None  # the person's own name at this clinic


class MyNameUpdate(In):
    name: str | None = Field(None, max_length=200)


class MeOut(BaseModel):
    email: str
    clinics: list[Membership]


# Procedures (price list)


class ProcedureCreate(In):
    name: str = Field(min_length=1, max_length=200)
    default_price: Fils = Field(description="Price before VAT, in fils")
    vat_category: VatCategory


class ProcedureUpdate(In):
    name: str | None = Field(None, min_length=1, max_length=200)
    default_price: Fils | None = None
    vat_category: VatCategory | None = None


class ProcedureOut(ORM):
    id: int
    clinic_id: int
    name: str
    default_price: int
    vat_category: VatCategory


# Patients


class PatientCreate(In):
    name: str = Field(min_length=1, max_length=200)
    phone: str | None = Field(None, max_length=30)
    email: EmailStr | None = None


class PatientUpdate(In):
    name: str | None = Field(None, min_length=1, max_length=200)
    phone: str | None = Field(None, max_length=30)
    email: EmailStr | None = None


class PatientOut(ORM):
    id: int
    clinic_id: int
    name: str
    phone: str | None
    email: str | None


class ImportError_(BaseModel):
    row: int
    error: str


class PatientImportResult(BaseModel):
    created: int
    skipped_duplicates: int
    errors: list[ImportError_]


# Treatment plans

PlanStatus = Literal["draft", "accepted", "in_progress", "completed", "cancelled"]


class PlanItemIn(In):
    procedure_id: int
    price: Fils | None = Field(None, description="Fils before VAT; defaults to the price list")
    tooth_number: str | None = Field(None, max_length=10)
    stage: str | None = Field(None, max_length=100)


class PlanCreate(In):
    patient_id: int
    doctor_id: int | None = None
    discount: Fils = Field(0, description="Fils, taken off before VAT")
    items: list[PlanItemIn] = Field(min_length=1, max_length=100)


class PlanUpdate(In):
    doctor_id: int | None = None
    discount: Fils | None = None
    items: list[PlanItemIn] | None = Field(None, min_length=1, max_length=100)


class PlanStatusIn(In):
    status: PlanStatus


class PlanItemOut(BaseModel):
    id: int
    procedure_id: int
    procedure_name: str
    tooth_number: str | None
    stage: str | None
    vat_category: VatCategory
    price: int
    discount: int
    net: int
    vat: int
    total: int


class InstalmentOut(BaseModel):
    id: int
    due_date: date
    amount: int
    status: Literal["due", "paid", "overdue"]


class PlanOut(BaseModel):
    id: int
    clinic_id: int
    patient_id: int
    doctor_id: int | None
    status: PlanStatus
    subtotal: int
    discount: int
    vat: int
    total: int
    paid: int
    balance: int
    items: list[PlanItemOut]
    instalments: list[InstalmentOut]


class ScheduleIn(In):
    deposit: Fils = Field(description="Fils")
    deposit_date: date
    instalments: int = Field(ge=0, le=120, description="Number of instalments after the deposit")
    first_due_date: date | None = None
    interval_months: int = Field(1, ge=1, le=12)


# Payments, invoices and credit notes

PaymentMethod = Literal["cash", "card", "bank_transfer"]


class PaymentCreate(In):
    treatment_plan_id: int
    amount: PositiveFils = Field(description="Fils")
    method: PaymentMethod
    received_at: datetime | None = Field(None, description="Defaults to now; UAE time if no time zone is given")
    request_key: RequestKey | None = None

    @field_validator("received_at")
    @classmethod
    def assume_uae_time(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=ZoneInfo("Asia/Dubai"))
        return value


class PaymentOut(ORM):
    id: int
    clinic_id: int
    patient_id: int
    treatment_plan_id: int | None
    amount: int
    method: PaymentMethod
    received_at: datetime
    recorded_by: str | None = Field(None, description="Name or email of the staff member who recorded it")


class InvoiceLineOut(ORM):
    description: str
    amount: int
    vat_rate: int
    vat_amount: int


class InvoiceOut(ORM):
    id: int
    clinic_id: int
    patient_id: int
    payment_id: int | None
    invoice_number: str | None
    patient_name: str | None
    type: str
    status: str
    issued_at: datetime | None
    total_zero_rated: int
    total_standard: int
    vat_amount: int
    total: int
    lines: list[InvoiceLineOut] = []


class PaymentResult(BaseModel):
    payment: PaymentOut
    invoice: InvoiceOut


class CreditNoteCreate(In):
    reason: str = Field(min_length=1, max_length=500)
    amount: PositiveFils | None = Field(None, description="Fils to refund; defaults to all that is left")
    request_key: RequestKey | None = None


class CreditNoteOut(ORM):
    id: int
    clinic_id: int
    invoice_id: int
    invoice_number: str
    credit_note_number: str
    reason: str
    issued_at: datetime
    total_zero_rated: int
    total_standard: int
    vat_amount: int
    total: int


class ShareLink(BaseModel):
    url: str
    whatsapp_url: str
    expires_at: datetime


class PatientBalance(BaseModel):
    patient_id: int
    plans_total: int
    paid: int
    balance: int
