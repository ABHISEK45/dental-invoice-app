from fastapi import Depends, HTTPException
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.auth import Account, current_account
from app.db import get_db
from app.models import Clinic, User


def find_member(db: Session, clinic_id: int, account: Account) -> User | None:
    """The clinic's active staff record for this account, or None.

    Staff are added by email. The first time they sign in, their record is
    linked to their Supabase account, and from then on it's matched by account.
    """
    user = db.scalar(
        select(User)
        .where(
            User.clinic_id == clinic_id,
            User.active.is_(True),
            or_(
                User.auth_user_id == account.id,
                (User.auth_user_id.is_(None)) & (func.lower(User.email) == account.email),
            ),
        )
        # Someone who changed their email can match twice; the linked record wins.
        .order_by(User.auth_user_id.nulls_last())
        .limit(1)
    )
    if user is not None and user.auth_user_id is None:
        link_account(db, user, account)
        db.commit()
    return user


def link_account(db: Session, user: User, account: Account) -> None:
    """Link a staff record to a Supabase account, in place of an old switched-off record."""
    db.execute(
        update(User)
        .where(User.clinic_id == user.clinic_id, User.auth_user_id == account.id, User.active.is_(False))
        .values(auth_user_id=None)
    )
    user.auth_user_id = account.id


def get_member(
    clinic_id: int, account: Account = Depends(current_account), db: Session = Depends(get_db)
) -> User:
    user = find_member(db, clinic_id, account)
    if user is None:
        # The same answer whether the clinic exists or not, so clinic ids can't be probed.
        raise HTTPException(404, "Clinic not found")
    return user


def get_clinic(member: User = Depends(get_member), db: Session = Depends(get_db)) -> Clinic:
    """The clinic in the URL, once we know the signed-in person works there."""
    return db.get(Clinic, member.clinic_id)


def owner_only(member: User = Depends(get_member)) -> User:
    if member.role != "owner":
        raise HTTPException(403, "Only the clinic owner can do this")
    return member


def get_in_clinic(db: Session, model, clinic: Clinic, obj_id: int):
    obj = db.get(model, obj_id)
    if obj is None or obj.clinic_id != clinic.id:
        raise HTTPException(404, f"{model.__name__} not found")
    return obj


def apply_update(obj, data, required: tuple[str, ...]) -> None:
    """Copy the fields the client sent. Required fields can't be cleared with null."""
    changes = data.model_dump(exclude_unset=True)
    cleared = [f for f in required if f in changes and changes[f] is None]
    if cleared:
        raise HTTPException(422, f"These fields can't be empty: {', '.join(cleared)}")
    for field, value in changes.items():
        setattr(obj, field, value)
