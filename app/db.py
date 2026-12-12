"""Подключение к PostgreSQL."""
import os
from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

engine = create_engine(
    os.environ["DATABASE_URL"],
    pool_size=5,          # сколько соединений держать открытыми
    max_overflow=5,       # сколько можно добавить при нагрузке
    pool_pre_ping=True,   # проверять соединение перед запросом (если база перезапускалась)
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def session_scope():
    """Транзакция: всё внутри либо сохранится целиком, либо откатится при ошибке."""
    session: Session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
