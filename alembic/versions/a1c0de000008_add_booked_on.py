"""add the booked-on date to appointments

The day the client made the booking. Existing appointments get the Paris date they were entered.

Revision ID: a1c0de000008
Revises: a1c0de000007
Create Date: 2026-12-30 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1c0de000008'
down_revision: Union[str, Sequence[str], None] = 'a1c0de000007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('appointments', sa.Column('booked_on', sa.Date(), nullable=True))
    # the hosted column is timestamptz; a naive timestamp is already Paris time
    op.execute("""
        UPDATE appointments SET booked_on = CASE
            WHEN pg_typeof(created_at) = 'timestamptz'::regtype THEN (created_at AT TIME ZONE 'Europe/Paris')::date
            ELSE created_at::date
        END
    """)
    op.alter_column('appointments', 'booked_on', existing_type=sa.Date(), nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('appointments', 'booked_on')
