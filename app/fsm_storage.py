"""Хранилище состояний aiogram в PostgreSQL (таблица bot_fsm).

Обычный MemoryStorage забывает всё при перезапуске бота: если клиент нажал
«Оставить заявку» и бот перезапустился, его следующее сообщение не станет заявкой.
Здесь состояние лежит в базе и переживает перезапуск.
"""
import asyncio
import json
from collections.abc import Mapping
from typing import Any

from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StorageKey
from sqlalchemy import text

from app.db import session_scope


def _key(key: StorageKey) -> str:
    parts = [key.bot_id, key.chat_id, key.user_id, key.thread_id, key.business_connection_id, key.destiny]
    return ":".join("" if p is None else str(p) for p in parts)


def _set_state(k: str, state: str | None) -> None:
    with session_scope() as s:
        s.execute(
            text(
                """
                INSERT INTO bot_fsm (key, state) VALUES (:k, :st)
                ON CONFLICT (key) DO UPDATE SET state = EXCLUDED.state, updated_at = now()
                """
            ),
            {"k": k, "st": state},
        )


def _get_state(k: str) -> str | None:
    with session_scope() as s:
        return s.execute(text("SELECT state FROM bot_fsm WHERE key = :k"), {"k": k}).scalar()


def _set_data(k: str, data: dict[str, Any]) -> None:
    with session_scope() as s:
        s.execute(
            text(
                """
                INSERT INTO bot_fsm (key, data) VALUES (:k, CAST(:d AS jsonb))
                ON CONFLICT (key) DO UPDATE SET data = EXCLUDED.data, updated_at = now()
                """
            ),
            {"k": k, "d": json.dumps(data, ensure_ascii=False)},
        )


def _get_data(k: str) -> dict[str, Any]:
    with session_scope() as s:
        data = s.execute(text("SELECT data FROM bot_fsm WHERE key = :k"), {"k": k}).scalar()
        return dict(data) if data else {}


class PostgresStorage(BaseStorage):
    async def set_state(self, key: StorageKey, state: str | State | None = None) -> None:
        value = state.state if isinstance(state, State) else state
        await asyncio.to_thread(_set_state, _key(key), value)

    async def get_state(self, key: StorageKey) -> str | None:
        return await asyncio.to_thread(_get_state, _key(key))

    async def set_data(self, key: StorageKey, data: Mapping[str, Any]) -> None:
        await asyncio.to_thread(_set_data, _key(key), dict(data))

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        return await asyncio.to_thread(_get_data, _key(key))

    async def close(self) -> None:
        pass   # соединениями управляет engine из app/db.py
