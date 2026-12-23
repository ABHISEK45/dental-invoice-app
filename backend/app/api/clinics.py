import io

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from PIL import Image
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import apply_update, get_clinic, get_in_clinic, get_member, link_account, owner_only
from app.auth import Account, current_account
from app.billing import lock_clinic
from app.db import get_db
from app.models import Clinic, User
from app.schemas import (
    ClinicCreate,
    ClinicOut,
    ClinicUpdate,
    Membership,
    MeOut,
    MyNameUpdate,
    UserCreate,
    UserOut,
    UserUpdate,
)

router = APIRouter(tags=["clinics"])

MAX_CLINICS_PER_OWNER = 20  # stops one account filling the database


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        clinic_id=user.clinic_id,
        email=user.email,
        name=user.name,
        role=user.role,
        active=user.active,
        signed_in=user.auth_user_id is not None,
    )


@router.get("/me", response_model=MeOut)
def me(account: Account = Depends(current_account), db: Session = Depends(get_db)):
    """The clinics the signed-in person works at."""
    rows = db.execute(
        select(User, Clinic.name)
        .join(Clinic, Clinic.id == User.clinic_id)
        .where(
            User.active.is_(True),
            or_(
                User.auth_user_id == account.id,
                (User.auth_user_id.is_(None)) & (func.lower(User.email) == account.email),
            ),
        )
        .order_by(Clinic.name, Clinic.id, User.auth_user_id.nulls_last())
    ).all()
    # One record per clinic. Someone who changed their email can match twice; the linked one wins.
    rows = list({user.clinic_id: (user, name) for user, name in reversed(rows)}.values())[::-1]
    unlinked = [user for user, _ in rows if user.auth_user_id is None]
    for user in unlinked:
        link_account(db, user, account)
    if unlinked:
        db.commit()
    return MeOut(
        email=account.email,
        clinics=[
            Membership(clinic_id=u.clinic_id, clinic_name=name, role=u.role, user_id=u.id, name=u.name)
            for u, name in rows
        ],
    )


@router.post("/clinics", response_model=ClinicOut, status_code=201)
def create_clinic(
    data: ClinicCreate, account: Account = Depends(current_account), db: Session = Depends(get_db)
):
    """Create a clinic. The person creating it becomes its owner."""
    owned = db.scalar(
        select(func.count()).select_from(User).where(User.auth_user_id == account.id, User.role == "owner")
    )
    if owned >= MAX_CLINICS_PER_OWNER:
        raise HTTPException(409, f"One account can set up {MAX_CLINICS_PER_OWNER} clinics at most")
    clinic = Clinic(**data.model_dump())
    db.add(clinic)
    db.flush()
    db.add(
        User(
            clinic_id=clinic.id,
            email=account.email,
            name=data.owner_name or None,
            role="owner",
            auth_user_id=account.id,
        )
    )
    db.commit()
    db.refresh(clinic)
    return clinic


@router.get("/clinics/{clinic_id}", response_model=ClinicOut)
def read_clinic(clinic: Clinic = Depends(get_clinic)):
    return clinic


@router.patch("/clinics/{clinic_id}", response_model=ClinicOut, dependencies=[Depends(owner_only)])
def update_clinic(
    data: ClinicUpdate, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    apply_update(clinic, data, required=("name", "invoice_prefix", "credit_note_prefix"))
    db.commit()
    db.refresh(clinic)
    return clinic


@router.patch("/clinics/{clinic_id}/me", response_model=UserOut)
def update_my_name(
    data: MyNameUpdate, member: User = Depends(get_member), db: Session = Depends(get_db)
):
    """Anyone can change the name shown for themselves; roles stay with the owner."""
    member.name = data.name or None
    db.commit()
    db.refresh(member)
    return user_out(member)


@router.get("/clinics/{clinic_id}/users", response_model=list[UserOut])
def list_users(clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)):
    users = db.scalars(select(User).where(User.clinic_id == clinic.id).order_by(User.id))
    return [user_out(u) for u in users]


@router.post(
    "/clinics/{clinic_id}/users",
    response_model=UserOut,
    status_code=201,
    dependencies=[Depends(owner_only)],
)
def create_user(
    data: UserCreate, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    """Add a doctor or staff member. They get access when they sign in with this email."""
    user = User(clinic_id=clinic.id, **data.model_dump())
    user.email = user.email.lower()
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A user with this email already exists in this clinic")
    db.refresh(user)
    return user_out(user)


@router.patch("/clinics/{clinic_id}/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    data: UserUpdate,
    clinic: Clinic = Depends(get_clinic),
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    """Change a staff member's name or role, or switch their access off or on."""
    # One change at a time, so two owners can't remove each other at the same moment.
    lock_clinic(db, clinic.id)
    db.refresh(owner)
    if owner.role != "owner" or not owner.active:
        raise HTTPException(403, "Only the clinic owner can do this")
    user = get_in_clinic(db, User, clinic, user_id)
    apply_update(user, data, required=("role", "active"))
    db.flush()  # so the count below sees the change
    owners_left = db.scalar(
        select(func.count()).select_from(User).where(
            User.clinic_id == clinic.id, User.role == "owner", User.active.is_(True)
        )
    )
    if owners_left == 0:
        db.rollback()
        raise HTTPException(409, "A clinic needs at least one active owner")
    db.commit()
    db.refresh(user)
    return user_out(user)


# Logo

MAX_LOGO_BYTES = 500 * 1024
# Only PNG and JPEG, recognised by their first bytes. (SVG is refused: it can
# pull in other files when the PDF is made.)
LOGO_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg"}
# A small file can unpack into a huge picture and use up the server's memory.
MAX_LOGO_PIXELS = 4000 * 4000


def logo_type(content: bytes) -> str | None:
    """The image's media type if it is a whole, readable PNG or JPEG."""
    try:
        with Image.open(io.BytesIO(content), formats=list(LOGO_TYPES)) as image:
            if image.width * image.height > MAX_LOGO_PIXELS:
                return None
            image.load()  # reads every pixel, so a cut-off file fails here
            return LOGO_TYPES.get(image.format)
    except Exception:
        return None


@router.put("/clinics/{clinic_id}/logo", response_model=ClinicOut, dependencies=[Depends(owner_only)])
def upload_logo(
    file: UploadFile, clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)
):
    """Upload the logo shown on invoices and credit notes (PNG or JPEG, 500 KB at most)."""
    content = file.file.read(MAX_LOGO_BYTES + 1)
    if len(content) > MAX_LOGO_BYTES:
        raise HTTPException(413, "The logo must be 500 KB or smaller")
    kind = logo_type(content)
    if kind is None:
        raise HTTPException(422, "The logo must be a PNG or JPEG image, 4000 x 4000 pixels at most")
    clinic.logo, clinic.logo_type = content, kind
    db.commit()
    db.refresh(clinic)
    return clinic


@router.delete("/clinics/{clinic_id}/logo", response_model=ClinicOut, dependencies=[Depends(owner_only)])
def delete_logo(clinic: Clinic = Depends(get_clinic), db: Session = Depends(get_db)):
    clinic.logo, clinic.logo_type = None, None
    db.commit()
    db.refresh(clinic)
    return clinic


@router.get("/clinics/{clinic_id}/logo")
def read_logo(clinic: Clinic = Depends(get_clinic)):
    if not clinic.has_logo:
        raise HTTPException(404, "This clinic has no logo")
    return Response(clinic.logo, media_type=clinic.logo_type, headers={"Cache-Control": "no-store"})
