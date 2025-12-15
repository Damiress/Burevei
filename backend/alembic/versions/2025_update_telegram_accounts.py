"""Update telegram_accounts to match new model

Revision ID: update_telegram_accounts
Revises: 112d1b3cdb4f
Create Date: 2025-12-04
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from app.modules.telegram_accounts.models import TelegramAccountStatus

# revision identifiers, used by Alembic.
revision = "update_telegram_accounts"
down_revision = "112d1b3cdb4f"
branch_labels = None
depends_on = None


def upgrade() -> None:

    # Telegram ID
    op.add_column(
        "telegram_accounts",
        sa.Column("telegram_id", sa.String(length=50), nullable=True)
    )
    op.create_index("ix_telegram_accounts_telegram_id", "telegram_accounts", ["telegram_id"])

    # Enum Status
    status_enum = postgresql.ENUM(
        TelegramAccountStatus,
        name="telegramaccountstatus",
        create_type=False
    )
    op.add_column(
        "telegram_accounts",
        sa.Column("status", status_enum, nullable=False, server_default="creating")
    )

    # TDATA encrypted
    op.add_column(
        "telegram_accounts",
        sa.Column("tdata_encrypted", sa.Text(), nullable=True)
    )

    # API credentials
    op.add_column(
        "telegram_accounts",
        sa.Column("api_id", sa.Integer(), nullable=True)
    )
    op.add_column(
        "telegram_accounts",
        sa.Column("api_hash", sa.String(length=100), nullable=True)
    )

    # Notes
    op.add_column(
        "telegram_accounts",
        sa.Column("notes", sa.Text(), nullable=True)
    )

    # Last activity
    op.add_column(
        "telegram_accounts",
        sa.Column("last_activity", sa.String(length=50), nullable=True)
    )

    # Flags
    op.add_column(
        "telegram_accounts",
        sa.Column("is_premium", sa.Boolean(), nullable=False, server_default=sa.text("false"))
    )
    op.add_column(
        "telegram_accounts",
        sa.Column("is_2fa_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false"))
    )


def downgrade() -> None:
    op.drop_column("telegram_accounts", "is_2fa_enabled")
    op.drop_column("telegram_accounts", "is_premium")
    op.drop_column("telegram_accounts", "last_activity")
    op.drop_column("telegram_accounts", "notes")
    op.drop_column("telegram_accounts", "api_hash")
    op.drop_column("telegram_accounts", "api_id")
    op.drop_column("telegram_accounts", "tdata_encrypted")
    op.drop_column("telegram_accounts", "status")
    op.drop_index("ix_telegram_accounts_telegram_id", table_name="telegram_accounts")
    op.drop_column("telegram_accounts", "telegram_id")
