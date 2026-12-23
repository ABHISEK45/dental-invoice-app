"""Request and response shapes. Money is always whole fils (1 AED = 100 fils)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

VatCategory = Literal["zero_rated", "standard"]
Role = Literal["owner", "doctor", "receptionist"]
TRN_PATTERN = r"^\d{15}$"  # 15-digit UAE Tax Registration Number


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# Clinics


class ClinicCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    address: str | None = None
    trn: str | None = Field(None, pattern=TRN_PATTERN)
    invoice_prefix: str = Field("INV-", max_length=20)
    credit_note_prefix: str = Field("CN-", max_length=20)


class ClinicUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    address: str | None = None
    trn: str | None = Field(None, pattern=TRN_PATTERN)
    invoice_prefix: str | None = Field(None, max_length=20)
    credit_note_prefix: str | None = Field(None, max_length=20)


class ClinicOut(ORM):
    id: int
    name: str
    address: str | None
    trn: str | None
    has_logo: bool = False
    currency: str
    invoice_prefix: str
    next_invoice_number: int
    credit_note_prefix: str
    next_credit_note_number: int


# Users (doctors and staff)


class UserCreate(BaseModel):
    email: EmailStr
    name: str | None = Field(None, max_length=200)
    role: Role


class UserUpdate(BaseModel):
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


class MeOut(BaseModel):
    email: str
    clinics: list[Membership]


# Procedures (price list)


class ProcedureCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    default_price: int = Field(ge=0, description="Price before VAT, in fils")
    vat_category: VatCategory


class ProcedureUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    default_price: int | None = Field(None, ge=0)
    vat_category: VatCategory | None = None


class ProcedureOut(ORM):
    id: int
    clinic_id: int
    name: str
    default_price: int
    vat_category: VatCategory


# Patients


class PatientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    phone: str | None = Field(None, max_length=30)
    email: EmailStr | None = None


class PatientUpdate(BaseModel):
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


class PlanItemIn(BaseModel):
    procedure_id: int
    price: int | None = Field(None, ge=0, description="Fils before VAT; defaults to the price list")
    tooth_number: str | None = Field(None, max_length=10)
    stage: str | None = Field(None, max_length=100)


class PlanCreate(BaseModel):
    patient_id: int
    doctor_id: int | None = None
    discount: int = Field(0, ge=0, description="Fils, taken off before VAT")
    items: list[PlanItemIn] = Field(min_length=1)


class PlanUpdate(BaseModel):
    doctor_id: int | None = None
    discount: int | None = Field(None, ge=0)
    items: list[PlanItemIn] | None = Field(None, min_length=1)


class PlanStatusIn(BaseModel):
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


class ScheduleIn(BaseModel):
    deposit: int = Field(ge=0, description="Fils")
    deposit_date: date
    instalments: int = Field(ge=0, le=120, description="Number of instalments after the deposit")
    first_due_date: date | None = None
    interval_months: int = Field(1, ge=1, le=12)


# Payments, invoices and credit notes

PaymentMethod = Literal["cash", "card", "bank_transfer"]


class PaymentCreate(BaseModel):
    treatment_plan_id: int
    amount: int = Field(gt=0, description="Fils")
    method: PaymentMethod
    received_at: datetime | None = Field(None, description="Defaults to now")


class PaymentOut(ORM):
    id: int
    clinic_id: int
    patient_id: int
    treatment_plan_id: int | None
    amount: int
    method: PaymentMethod
    received_at: datetime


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


class CreditNoteCreate(BaseModel):
    reason: str = Field(min_length=1, max_length=500)
    amount: int | None = Field(None, gt=0, description="Fils to refund; defaults to all that is left")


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
