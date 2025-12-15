"""add hashed_password to users

Revision ID: 112d1b3cdb4f
Revises: 003_add_analytics
Create Date: 2025-12-02 17:58:28.705674
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "112d1b3cdb4f"
down_revision: Union[str, None] = "003_add_analytics"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Добавляем новую колонку hashed_password в users
    op.add_column(
        "users",
        sa.Column(
            "hashed_password",
            sa.String(length=255),
            nullable=False,
            server_default="",
        ),
    )

    # Если в старой схеме была колонка password_hash — аккуратно дропнем её
    # (через raw SQL, чтобы не падать, если её нет)
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS password_hash")


def downgrade() -> None:
    # Откат: вернём password_hash и уберём hashed_password
    op.add_column(
        "users",
        sa.Column(
            "password_hash",
            sa.String(length=255),
            nullable=False,
            server_default="",
        ),
    )
    op.drop_column("users", "hashed_password")
