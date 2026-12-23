"""clinic phone and email

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-23 18:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('clinics', sa.Column('phone', sa.String(length=30), nullable=True))
    op.add_column('clinics', sa.Column('email', sa.String(length=254), nullable=True))


def downgrade() -> None:
    op.drop_column('clinics', 'email')
    op.drop_column('clinics', 'phone')
