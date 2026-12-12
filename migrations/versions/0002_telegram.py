"""Telegram-канал: телефон необязателен, добавлены telegram_id и username

Revision ID: 0002_telegram
Revises: 0001_init
"""
from alembic import op

revision = "0002_telegram"
down_revision = "0001_init"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        -- Telegram не присылает телефон, пока человек сам не поделится
        ALTER TABLE clients ALTER COLUMN phone DROP NOT NULL;
        ALTER TABLE clients ADD COLUMN telegram_id BIGINT UNIQUE;
        ALTER TABLE clients ADD COLUMN username TEXT;

        -- Но хотя бы один способ связи должен быть
        ALTER TABLE clients ADD CONSTRAINT chk_client_contact
            CHECK (phone IS NOT NULL OR telegram_id IS NOT NULL);

        -- Один открытый диалог на клиента В КАЖДОМ канале (WhatsApp и Telegram отдельно)
        DROP INDEX uq_one_open_conversation;
        CREATE UNIQUE INDEX uq_one_open_conversation
            ON conversations(client_id, channel) WHERE status = 'open';
        """
    )


def downgrade() -> None:
    # Откат сработает, только если нет клиентов без телефона
    # и ни у кого нет открытых диалогов сразу в двух каналах
    op.execute(
        """
        DROP INDEX uq_one_open_conversation;
        CREATE UNIQUE INDEX uq_one_open_conversation
            ON conversations(client_id) WHERE status = 'open';
        ALTER TABLE clients DROP CONSTRAINT chk_client_contact;
        ALTER TABLE clients DROP COLUMN username;
        ALTER TABLE clients DROP COLUMN telegram_id;
        ALTER TABLE clients ALTER COLUMN phone SET NOT NULL;
        """
    )
