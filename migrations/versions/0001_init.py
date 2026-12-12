"""Начальная схема CRM: таблицы, индексы, триггеры

Revision ID: 0001_init
Revises:
"""
from pathlib import Path

from alembic import op

revision = "0001_init"
down_revision = None
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parents[1] / "sql" / "0001_init.sql"


def upgrade() -> None:
    op.execute(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS deal_status_history, deals, messages,
            conversations, client_tags, tags, clients, managers CASCADE;
        DROP FUNCTION IF EXISTS set_updated_at, log_deal_status, touch_conversation;
        """
    )
