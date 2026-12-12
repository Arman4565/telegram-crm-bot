"""
Как встроить CRM в твоего WhatsApp-бота.

В твоём боте есть место, где приходит входящее сообщение
(обработчик вебхука или цикл опроса). Там вызывай handle_message(),
а ответ отправляй в WhatsApp как раньше.
"""
from app.crm import get_history, save_incoming, save_outgoing
from app.db import session_scope


def generate_reply(text: str, history: list[dict]) -> str:
    """ТВОЙ текущий код ответа (OpenAI, сценарий, меню и т.п.)."""
    return f"Получили: {text}"


def handle_message(phone: str, text: str, message_id: str, name: str | None = None) -> str | None:
    """
    phone      — номер отправителя от WhatsApp (например '77011234567')
    text       — текст сообщения
    message_id — уникальный ID сообщения от WhatsApp (wamid / idMessage)
    Возвращает текст ответа или None, если сообщение уже обрабатывали.
    """
    with session_scope() as s:
        msg = save_incoming(s, phone, text, external_id=message_id, name=name)
        if msg is None:
            return None  # повтор вебхука — не отвечаем второй раз

        history = [
            {"role": "user" if m.direction == "in" else "assistant", "content": m.body}
            for m in get_history(s, msg.conversation_id, limit=20)
        ]

    reply = generate_reply(text, history)  # ИИ вызываем ВНЕ транзакции — он долгий

    with session_scope() as s:
        save_outgoing(s, msg.conversation_id, reply)

    return reply


if __name__ == "__main__":
    # Проверка без WhatsApp: два одинаковых вебхука
    print(handle_message("8 701 123 45 67", "Сколько стоит кухня?", "wamid.demo1", "Дана"))
    print(handle_message("8 701 123 45 67", "Сколько стоит кухня?", "wamid.demo1", "Дана"))  # None
