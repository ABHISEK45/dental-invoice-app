"""Request and response shapes. Money is always whole fils (1 AED = 100 fils)."""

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
    logo_path: str | None = None
    invoice_prefix: str = Field("INV-", max_length=20)
    credit_note_prefix: str = Field("CN-", max_length=20)


class ClinicUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    address: str | None = None
    trn: str | None = Field(None, pattern=TRN_PATTERN)
    logo_path: str | None = None
    invoice_prefix: str | None = Field(None, max_length=20)
    credit_note_prefix: str | None = Field(None, max_length=20)


class ClinicOut(ORM):
    id: int
    name: str
    address: str | None
    trn: str | None
    logo_path: str | None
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


class UserOut(ORM):
    id: int
    clinic_id: int
    email: str
    name: str | None
    role: Role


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
