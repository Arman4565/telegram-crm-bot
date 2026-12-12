"""Логика CRM: всё, что боты и админка делают с базой."""
from decimal import Decimal

from sqlalchemy import delete, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Client, Conversation, Deal, Message
from app.phone import normalize_phone


# ---------- Клиенты ----------

def get_or_create_client(s: Session, raw_phone: str, name: str | None = None) -> Client:
    """WhatsApp: найти клиента по телефону или создать. Безопасно при одновременных запросах."""
    phone = normalize_phone(raw_phone)
    s.execute(
        insert(Client)
        .values(phone=phone, name=name, source="whatsapp")
        .on_conflict_do_nothing(index_elements=["phone"])
    )
    client = s.scalars(select(Client).where(Client.phone == phone)).one()
    if name and not client.name:
        client.name = name
    return client


def get_or_create_tg_client(
    s: Session, telegram_id: int, name: str | None = None, username: str | None = None
) -> Client:
    """Telegram: найти клиента по telegram_id или создать."""
    s.execute(
        insert(Client)
        .values(telegram_id=telegram_id, name=name, username=username, source="telegram")
        .on_conflict_do_nothing(index_elements=["telegram_id"])
    )
    client = s.scalars(select(Client).where(Client.telegram_id == telegram_id)).one()
    if name and not client.name:
        client.name = name
    if username:
        client.username = username
    return client


def attach_phone(s: Session, client_id: int, raw_phone: str) -> Client:
    """
    Клиент из Telegram поделился номером.
    Если этот номер уже есть в базе (например, человек раньше писал в WhatsApp),
    сливаем два профиля в один, чтобы не было дублей.
    """
    phone = normalize_phone(raw_phone)
    tg_client = s.get(Client, client_id)
    existing = s.scalars(select(Client).where(Client.phone == phone)).one_or_none()

    if existing is None or existing.id == tg_client.id:
        tg_client.phone = phone
        return tg_client

    if existing.telegram_id is not None:
        # Номер уже привязан к другому Telegram-аккаунту — ничего не трогаем
        return tg_client

    params = {"old": tg_client.id, "new": existing.id}
    s.execute(text("UPDATE conversations SET client_id = :new WHERE client_id = :old"), params)
    s.execute(text("UPDATE deals SET client_id = :new WHERE client_id = :old"), params)
    s.execute(
        text(
            "INSERT INTO client_tags(client_id, tag_id) "
            "SELECT :new, tag_id FROM client_tags WHERE client_id = :old "
            "ON CONFLICT DO NOTHING"
        ),
        params,
    )

    telegram_id, username = tg_client.telegram_id, tg_client.username
    s.execute(delete(Client).where(Client.id == tg_client.id))
    s.expunge(tg_client)

    existing.telegram_id = telegram_id
    existing.username = username
    s.flush()
    return existing


# ---------- Диалоги ----------

def get_open_conversation(s: Session, client_id: int, channel: str = "whatsapp") -> Conversation:
    """Открытый диалог клиента в канале. Нет — создаём (в базе может быть только один открытый)."""
    s.execute(
        insert(Conversation)
        .values(client_id=client_id, channel=channel)
        .on_conflict_do_nothing(
            index_elements=["client_id", "channel"],
            index_where=Conversation.status == "open",
        )
    )
    return s.scalars(
        select(Conversation).where(
            Conversation.client_id == client_id,
            Conversation.channel == channel,
            Conversation.status == "open",
        )
    ).one()


# ---------- Сообщения ----------

def _insert_incoming(s: Session, conversation_id: int, text_: str, external_id: str) -> Message | None:
    msg_id = s.scalar(
        insert(Message)
        .values(conversation_id=conversation_id, external_id=external_id, direction="in", body=text_)
        .on_conflict_do_nothing(index_elements=["external_id"])
        .returning(Message.id)
    )
    return None if msg_id is None else s.get(Message, msg_id)


def save_incoming(
    s: Session, raw_phone: str, text_: str, external_id: str, name: str | None = None
) -> Message | None:
    """WhatsApp: сохранить входящее. None = повтор вебхука, отвечать НЕ надо."""
    client = get_or_create_client(s, raw_phone, name)
    conv = get_open_conversation(s, client.id, "whatsapp")
    return _insert_incoming(s, conv.id, text_, external_id)


def save_incoming_tg(
    s: Session,
    telegram_id: int,
    text_: str,
    external_id: str,
    name: str | None = None,
    username: str | None = None,
) -> Message | None:
    """Telegram: сохранить входящее. None = уже сохраняли."""
    client = get_or_create_tg_client(s, telegram_id, name, username)
    conv = get_open_conversation(s, client.id, "telegram")
    return _insert_incoming(s, conv.id, text_, external_id)


def save_outgoing(
    s: Session,
    conversation_id: int,
    text_: str,
    external_id: str | None = None,
    manager_id: int | None = None,
) -> Message:
    """Сохранить ответ бота (manager_id=None) или менеджера."""
    msg = Message(
        conversation_id=conversation_id,
        external_id=external_id,
        direction="out",
        body=text_,
        sent_by_manager=manager_id,
    )
    s.add(msg)
    s.flush()
    return msg


def get_history(s: Session, conversation_id: int, limit: int = 20) -> list[Message]:
    """Последние N сообщений диалога по порядку — например, для контекста ИИ."""
    rows = s.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit)
    ).all()
    return list(reversed(rows))


# ---------- Сделки ----------

def create_deal(
    s: Session, client_id: int, title: str, amount: Decimal | None = None, manager_id: int | None = None
) -> Deal:
    deal = Deal(client_id=client_id, title=title, amount=amount, manager_id=manager_id)
    s.add(deal)
    s.flush()
    return deal


def change_deal_status(
    s: Session, deal_id: int, new_status: str, expected_version: int, manager_id: int | None = None
) -> bool:
    """
    Сменить статус сделки с защитой от одновременной правки.
    False = кто-то уже изменил сделку раньше; нужно перечитать её и показать менеджеру.
    """
    updated_id = s.scalar(
        update(Deal)
        .where(Deal.id == deal_id, Deal.version == expected_version)
        .values(status=new_status, manager_id=manager_id, version=Deal.version + 1)
        .returning(Deal.id)
    )
    return updated_id is not None
