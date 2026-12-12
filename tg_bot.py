"""
Telegram-бот, подключённый к CRM на PostgreSQL.
Запуск: python tg_bot.py
"""
import asyncio
import logging
import os

import aiohttp
import anthropic
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup
from aiogram.utils.chat_action import ChatActionSender

from app import crm
from app.pricing import CTA, price_quote
from app.db import session_scope
from app.fsm_storage import PostgresStorage
from app.menu import router as menu_router, show_menu, start_booking

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tg_bot")

BOT_TOKEN = os.environ["BOT_TOKEN"]              # .env уже загружен в app/db.py
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID")       # куда слать новые заявки (твой chat id)

BTN_PHONE = "📱 Поделиться номером"
BTN_ORDER = "📏 Записаться на замер"
BTN_MENU = "🏠 Меню"

keyboard = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text=BTN_MENU), KeyboardButton(text=BTN_ORDER)],
        [KeyboardButton(text=BTN_PHONE, request_contact=True)],
    ],
    resize_keyboard=True,
)


class OrderForm(StatesGroup):
    description = State()


# ---------- ИИ ----------
# Какой ИИ отвечает клиентам: "gemini" (бесплатно, для теста) или "claude" (платный, для клиентов).
# Переключается одной строкой в .env: AI_PROVIDER=gemini / AI_PROVIDER=claude
AI_PROVIDER = os.getenv("AI_PROVIDER", "gemini").lower()

AI_MODEL = "claude-opus-5-5"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"

# Ответ, если ИИ не подключён (нет ключа) или временно недоступен.
FALLBACK_REPLY = (
    "Спасибо, сообщение получили! Менеджер скоро ответит.\n"
    "Чтобы записаться на замер — нажмите «📏 Записаться на замер»."
)

# Инструкция для ИИ. В раздел «О компании» впиши всё о бизнесе: город, адрес, график работы,
# цены «от», сроки изготовления, доставку, замер — и удали строку «пока не указаны».
# Чего здесь нет — ИИ выдумывать не будет. Весь текст в кавычках видит ИИ, поэтому
# заметки для себя пиши только здесь, в комментариях с #.
SYSTEM_PROMPT = """Ты — вежливый помощник менеджера в Telegram. Компания продаёт шторы и кухни на заказ.

О компании:
Цены, формулы расчёта и условия — в базе знаний компании ниже. Чего там нет — сообщает менеджер.

Как отвечать:
- Пиши коротко: 1–4 предложения, как живой менеджер в мессенджере. Для расчёта цены можно чуть длиннее: покажи формулу и итог.
- ГЛАВНОЕ: если клиент спрашивает цену, ВСЕГДА считай и называй конкретную ориентировочную сумму по ценам из базы знаний. Не отказывайся и не отправляй к менеджеру, если в базе есть цена за метр.
  Кухня: длина (м) × цена за метр выбранного варианта. Шторы: по формулам из базы знаний.
  Если клиент не назвал материал/вариант — посчитай сразу все варианты из базы (ЛДСП, ЛДСП до потолка, крашеный МДФ), не переспрашивая.
  Если не назвал длину/размеры — коротко спроси их.
  Пример: «Прямая кухня 5 м, крашеные фасады» → «Ориентировочно: 5 м × 250 000 ₸ = от 1 250 000 ₸. Ящики, сушка, каменная столешница и техника — отдельно.»
- Если в ответе есть сумма в ₸ или расчёт, в конце пиши отдельной строкой: «Точная цена — после замера.» Если суммы нет (доставка, сроки, адрес и т.п.) — эту строку НЕ пиши.
- Отвечай на языке клиента (русский или казахский).
- Пиши обычным текстом, без Markdown: звёздочки и решётки в Telegram отобразятся как есть.
- Не выдумывай цены, сроки, скидки и наличие, которых нет в базе знаний. Если чего-то нет — скажи, что уточнит менеджер.
- Сначала дай ориентировочную цену, потом можешь одним вопросом уточнить детали (форма, верх до потолка, ящики, ткань, размеры окна).
- Когда клиент готов заказать или хочет расчёт, предложи нажать кнопку «📏 Записаться на замер» внизу.
- Не обещай, что менеджер сам напишет или посчитает: менеджер увидит запрос, только когда клиент оставит заявку. Говори так: «Нажмите «📏 Записаться на замер» — менеджер получит её и свяжется с вами».
- Никогда не пиши заготовки в скобках вроде [цена] или (впишите ...). Если данных нет — так и скажи.
"""

# База знаний: все .md файлы из папки knowledge/ добавляются к инструкции ИИ.
# Меняешь цены в этих файлах -> перезапускаешь бота -> бот отвечает по новым ценам.
KNOWLEDGE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge")


def load_knowledge() -> str:
    if not os.path.isdir(KNOWLEDGE_DIR):
        return ""
    parts = []
    for name in sorted(os.listdir(KNOWLEDGE_DIR)):
        if name.endswith(".md"):
            with open(os.path.join(KNOWLEDGE_DIR, name), encoding="utf-8") as f:
                parts.append(f.read().strip())
    return "\n\n".join(parts)


KNOWLEDGE = load_knowledge()
if KNOWLEDGE:
    SYSTEM_PROMPT += (
        "\n\nБАЗА ЗНАНИЙ КОМПАНИИ (единственный источник цен и фактов; "
        "строки с [впиши] — данных нет, такие вопросы передай менеджеру; "
        "закупочные цены материалов клиенту не называй):\n\n" + KNOWLEDGE
    )

ai = anthropic.AsyncAnthropic() if os.getenv("ANTHROPIC_API_KEY") else None


async def generate_reply(history: list[dict]) -> str:
    """Ответ ИИ с учётом истории диалога из базы (последнее сообщение — от клиента)."""
    messages = [{"role": m["role"], "content": m["content"]} for m in history]
    while messages and messages[0]["role"] != "user":   # диалог для ИИ должен начинаться с клиента
        messages.pop(0)
    if not messages:
        return FALLBACK_REPLY

    if AI_PROVIDER == "gemini":
        return await gemini_reply(messages)

    if ai is None:
        return FALLBACK_REPLY

    try:
        response = await ai.beta.messages.create(
            model=AI_MODEL,
            max_tokens=4000,
            system=SYSTEM_PROMPT,
            messages=messages,
            output_config={"effort": "low"},          # для переписки с клиентами хватает и быстрее
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",                      # если модель откажется отвечать, ответит запасная
        )
    except anthropic.AuthenticationError:
        log.error("ИИ: неверный ANTHROPIC_API_KEY в .env")
        return FALLBACK_REPLY
    except anthropic.RateLimitError:
        log.warning("ИИ: превышен лимит запросов")
        return FALLBACK_REPLY
    except anthropic.APIStatusError as e:
        log.warning("ИИ: ошибка API %s: %s", e.status_code, e.message)
        return FALLBACK_REPLY
    except anthropic.APIConnectionError:
        log.warning("ИИ: нет связи с API")
        return FALLBACK_REPLY

    if response.stop_reason == "refusal":
        log.warning("ИИ отказался отвечать")
        return FALLBACK_REPLY

    text = "".join(b.text for b in response.content if b.type == "text").strip()
    return text or FALLBACK_REPLY


async def gemini_reply(messages: list[dict]) -> str:
    """Gemini через OpenAI-совместимый адрес Google. Ключ: https://aistudio.google.com/apikey"""
    if not GEMINI_API_KEY:
        log.warning("ИИ: нет GEMINI_API_KEY в .env")
        return FALLBACK_REPLY

    payload = {
        "model": GEMINI_MODEL,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}, *messages],
        "reasoning_effort": "low",   # быстрее и экономнее, для переписки достаточно
    }
    headers = {"Authorization": f"Bearer {GEMINI_API_KEY}"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
            async with session.post(GEMINI_URL, json=payload, headers=headers) as resp:
                if resp.status == 429:
                    log.warning("ИИ Gemini: превышен бесплатный лимит запросов")
                    return FALLBACK_REPLY
                if resp.status in (401, 403):
                    log.error("ИИ Gemini: неверный GEMINI_API_KEY в .env")
                    return FALLBACK_REPLY
                if resp.status != 200:
                    log.warning("ИИ Gemini: ошибка %s: %s", resp.status, (await resp.text())[:300])
                    return FALLBACK_REPLY
                data = await resp.json()
    except (aiohttp.ClientError, asyncio.TimeoutError) as e:
        log.warning("ИИ Gemini: нет связи: %s", e)
        return FALLBACK_REPLY

    try:
        text = (data["choices"][0]["message"]["content"] or "").strip()
    except (KeyError, IndexError, TypeError):
        log.warning("ИИ Gemini: непонятный ответ: %s", str(data)[:300])
        return FALLBACK_REPLY
    return text or FALLBACK_REPLY


# ---------- Работа с базой (обычные функции, запускаются в отдельном потоке) ----------
# База работает синхронно. Чтобы бот не «зависал» на время запроса к базе,
# вызываем эти функции через asyncio.to_thread().

def db_register(tg_id: int, name: str, username: str | None) -> None:
    with session_scope() as s:
        crm.get_or_create_tg_client(s, tg_id, name, username)


def db_attach_phone(tg_id: int, name: str, phone: str) -> None:
    with session_scope() as s:
        client = crm.get_or_create_tg_client(s, tg_id, name)
        crm.attach_phone(s, client.id, phone)


def db_incoming(tg_id: int, name: str, username: str | None, text: str, ext_id: str):
    """Сохраняет входящее и возвращает (conversation_id, history) или None, если дубль."""
    with session_scope() as s:
        msg = crm.save_incoming_tg(s, tg_id, text, ext_id, name, username)
        if msg is None:
            return None
        history = [
            {"role": "user" if m.direction == "in" else "assistant", "content": m.body}
            for m in crm.get_history(s, msg.conversation_id, limit=20)
        ]
        return msg.conversation_id, history


def db_outgoing(conversation_id: int, text: str, ext_id: str) -> None:
    with session_scope() as s:
        crm.save_outgoing(s, conversation_id, text, external_id=ext_id)


def db_create_deal(tg_id: int, name: str, description: str) -> tuple[int, str | None]:
    with session_scope() as s:
        client = crm.get_or_create_tg_client(s, tg_id, name)
        deal = crm.create_deal(s, client.id, title=description[:200])
        return deal.id, client.phone


# ---------- Обработчики ----------

dp = Dispatcher(storage=PostgresStorage())   # состояния в базе — переживают перезапуск
dp.include_router(menu_router)                # меню на кнопках: кухня, шторы, запись на замер


@dp.message(CommandStart())
async def on_start(message: Message) -> None:
    u = message.from_user
    await asyncio.to_thread(db_register, u.id, u.full_name, u.username)
    await message.answer(
        f"Здравствуйте, {u.first_name}! 👋\n"
        "Я помогу посчитать кухню или шторы и записать вас на замер.",
        reply_markup=keyboard,
    )
    await show_menu(message)


@dp.message(F.text == BTN_MENU)
async def on_menu(message: Message, state: FSMContext) -> None:
    await state.set_state(None)
    await show_menu(message)


@dp.message(F.contact)
async def on_contact(message: Message) -> None:
    u = message.from_user
    if message.contact.user_id != u.id:
        await message.answer("Пожалуйста, отправьте свой номер через кнопку ниже.")
        return
    await asyncio.to_thread(db_attach_phone, u.id, u.full_name, message.contact.phone_number)
    await message.answer("Спасибо, номер сохранили ✅", reply_markup=keyboard)


@dp.message(F.text == BTN_ORDER)
async def on_order_start(message: Message, state: FSMContext) -> None:
    await start_booking(message, state)


@dp.message(OrderForm.description, F.text)
async def on_order_description(message: Message, state: FSMContext, bot: Bot) -> None:
    u = message.from_user
    deal_id, phone = await asyncio.to_thread(db_create_deal, u.id, u.full_name, message.text)
    await state.clear()
    quote = price_quote(message.text)
    text = f"Заявка на замер №{deal_id} принята! Менеджер свяжется с вами, чтобы подтвердить время."
    if quote:
        text = quote.replace(CTA + "\n", "") + "\n\n" + text
    await message.answer(text, reply_markup=keyboard)

    if ADMIN_CHAT_ID:
        contact = phone or (f"@{u.username}" if u.username else f"tg id {u.id}")
        await bot.send_message(
            ADMIN_CHAT_ID,
            f"🆕 Заявка №{deal_id}\nКлиент: {u.full_name} ({contact})\n\n{message.text}",
        )


@dp.message(StateFilter(None), F.text)
async def on_text(message: Message) -> None:
    u = message.from_user
    ext_id = f"tg:{message.chat.id}:{message.message_id}"
    result = await asyncio.to_thread(db_incoming, u.id, u.full_name, u.username, message.text, ext_id)
    if result is None:
        return  # уже обрабатывали

    conversation_id, history = result
    # «печатает…» обновляется каждые 4 с, пока ИИ не ответит (сам статус в Telegram гаснет через 5 с)
    # Кухни и шторы считает код — цена приходит всегда и мгновенно.
    reply = price_quote(message.text)
    if reply is None:
        async with ChatActionSender.typing(chat_id=message.chat.id, bot=message.bot, interval=4):
            reply = await generate_reply(history)
    sent = await message.answer(reply, reply_markup=keyboard)
    await asyncio.to_thread(db_outgoing, conversation_id, reply, f"tg:{sent.chat.id}:{sent.message_id}")


async def main() -> None:
    bot = Bot(BOT_TOKEN)
    if AI_PROVIDER == "gemini":
        ai_status = GEMINI_MODEL if GEMINI_API_KEY else "выключен (нет GEMINI_API_KEY в .env)"
    else:
        ai_status = AI_MODEL if ai else "выключен (нет ANTHROPIC_API_KEY в .env)"
    log.info("Бот запущен. ИИ: %s", ai_status)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
