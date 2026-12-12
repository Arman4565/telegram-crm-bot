"""Состояния Telegram-бота (например, «клиент пишет заявку») в базе, чтобы переживали перезапуск

Revision ID: 0003_bot_fsm
Revises: 0002_telegram
"""
from alembic import op

revision = "0003_bot_fsm"
down_revision = "0002_telegram"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE bot_fsm (
            key        TEXT PRIMARY KEY,                 -- бот:чат:пользователь
            state      TEXT,                             -- например 'OrderForm:description'
            data       JSONB NOT NULL DEFAULT '{}'::jsonb,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE bot_fsm;")
