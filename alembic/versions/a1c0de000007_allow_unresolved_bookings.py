"""allow appointments without a Package or amounts

A Submission that cannot be fully resolved is kept as a needs_assignment appointment, so its Package,
Package price version and amounts may be empty.

Revision ID: a1c0de000007
Revises: a1c0de000006
Create Date: 2026-12-28 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1c0de000007'
down_revision: Union[str, Sequence[str], None] = 'a1c0de000006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = {
    'package_id': sa.Integer(),
    'package_price_id': sa.Integer(),
    'price_at_booking': sa.Float(),
    'deposit_amount': sa.Float(),
    'remaining_amount': sa.Float(),
}


def upgrade() -> None:
    """Upgrade schema."""
    for name, type_ in COLUMNS.items():
        op.alter_column('appointments', name, existing_type=type_, nullable=True)


def downgrade() -> None:
    """Downgrade schema. Fails while unresolved bookings exist: resolve or delete them first."""
    for name, type_ in COLUMNS.items():
        op.alter_column('appointments', name, existing_type=type_, nullable=False)
