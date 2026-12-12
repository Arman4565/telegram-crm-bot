"""
Меню на кнопках: расчёт кухни, расчёт штор, запись на замер.
Работает без ИИ — бесплатно, мгновенно и без лимитов.
"""
import asyncio
import os
from datetime import date, timedelta
from decimal import Decimal

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app import crm
from app.db import session_scope
from app.pricing import PORTIERE, SYSTEMS, TULLE, curtain_calc, kitchen_calc, parse_sizes

router = Router()
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID")

WORK_HOURS = range(9, 18)          # время замера: 9:00 … 17:00
DAYS_AHEAD = 7                     # сколько дней показывать для записи
WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


class Calc(StatesGroup):
    kitchen_length = State()       # клиент вводит свою длину кухни
    curtain_size = State()         # клиент вводит свой размер
    book_address = State()         # адрес для замера


# ---------- клавиатуры ----------

def kb(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for row in rows:
        b.row(*[InlineKeyboardButton(text=t, callback_data=d) for t, d in row])
    return b.as_markup()


MAIN_MENU = kb([
    [("🍳 Кухня — расчёт", "m:kitchen"), ("🪟 Шторы — расчёт", "m:curtains")],
    [("📏 Записаться на замер", "m:book")],
    [("❓ Задать вопрос", "m:ask")],
])

AFTER_QUOTE = kb([
    [("📏 Записаться на замер", "m:book")],
    [("🔁 Посчитать ещё", "m:menu")],
])

BACK = ("⬅️ В меню", "m:menu")


def length_kb(prefix: str, values: list[str]) -> InlineKeyboardMarkup:
    rows, row = [], []
    for v in values:
        row.append((f"{v.replace('.', ',')} м", f"{prefix}{v}"))
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([("✍️ Ввести свой размер", f"{prefix}other")])
    rows.append([BACK])
    return kb(rows)


# ---------- главное меню ----------

async def show_menu(message: Message, text: str = "Что вас интересует?") -> None:
    await message.answer(text, reply_markup=MAIN_MENU)


@router.callback_query(F.data == "m:menu")
async def cb_menu(c: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(None)
    await c.message.answer("Что вас интересует?", reply_markup=MAIN_MENU)
    await c.answer()


@router.callback_query(F.data == "m:ask")
async def cb_ask(c: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(None)
    await c.message.answer("Напишите ваш вопрос сообщением — отвечу 🙂")
    await c.answer()


# ---------- КУХНЯ ----------

@router.callback_query(F.data == "m:kitchen")
async def cb_kitchen(c: CallbackQuery) -> None:
    await c.message.edit_text("🍳 Какая форма кухни?", reply_markup=kb([
        [("Прямая", "k:shape:straight"), ("Угловая", "k:shape:corner"), ("П-образная", "k:shape:u")],
        [BACK],
    ]))
    await c.answer()


@router.callback_query(F.data.startswith("k:shape:"))
async def cb_kitchen_shape(c: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(k_shape=c.data.split(":")[2])
    await c.message.edit_text("Материал кухни?", reply_markup=kb([
        [("ЛДСП — от 150 000 ₸/м", "k:mat:ldsp")],
        [("ЛДСП, верх до потолка — от 190 000 ₸/м", "k:mat:tall")],
        [("Крашеный МДФ — от 250 000 ₸/м", "k:mat:mdf")],
        [BACK],
    ]))
    await c.answer()


@router.callback_query(F.data.startswith("k:mat:"))
async def cb_kitchen_mat(c: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(k_mat=c.data.split(":")[2])
    shape = (await state.get_data()).get("k_shape")
    hint = "" if shape == "straight" else "\n(для угловой и П-образной — сумма длин всех стен)"
    await c.message.edit_text(
        "Длина кухни?" + hint,
        reply_markup=length_kb("k:len:", ["2", "2.5", "3", "3.5", "4", "4.5", "5", "6"]),
    )
    await c.answer()


async def _kitchen_result(message: Message, state: FSMContext, length: float) -> None:
    data = await state.get_data()
    text, total = kitchen_calc(data.get("k_shape", "straight"), data.get("k_mat", "ldsp"), length)
    await state.update_data(last_quote=text, last_amount=total)
    await state.set_state(None)
    await message.answer(text, reply_markup=AFTER_QUOTE)


@router.callback_query(F.data.startswith("k:len:"))
async def cb_kitchen_len(c: CallbackQuery, state: FSMContext) -> None:
    value = c.data.split(":")[2]
    if value == "other":
        await state.set_state(Calc.kitchen_length)
        await c.message.answer("Напишите длину кухни в метрах, например 3,7. Для угловой — длины стен через «и»: 2,5 и 1,8")
    else:
        await _kitchen_result(c.message, state, float(value))
    await c.answer()


@router.message(Calc.kitchen_length, F.text)
async def msg_kitchen_len(m: Message, state: FSMContext) -> None:
    sizes = parse_sizes(m.text)
    if not sizes:
        await m.answer("Не понял размер 🙈 Напишите число в метрах, например 3,7")
        return
    await _kitchen_result(m, state, round(sum(sizes), 2))


# ---------- ШТОРЫ ----------

@router.callback_query(F.data == "m:curtains")
async def cb_curtains(c: CallbackQuery) -> None:
    await c.message.edit_text("🪟 Что нужно?", reply_markup=kb([
        [("Портьеры", "c:type:portiere"), ("Тюль", "c:type:tulle")],
        [("Рулонные", "c:type:roll"), ("Римские", "c:type:roman"), ("Жалюзи", "c:type:blinds")],
        [BACK],
    ]))
    await c.answer()


@router.callback_query(F.data.startswith("c:type:"))
async def cb_curtain_type(c: CallbackQuery, state: FSMContext) -> None:
    kind = c.data.split(":")[2]
    await state.update_data(c_kind=kind, c_fabric=None)
    if kind == "portiere":
        rows = [[(f"{n.replace('Портьера, ', '').capitalize()} — {p:,} ₸/м".replace(",", " "), f"c:fab:{k}")] for k, (n, p) in PORTIERE.items()]
        await c.message.edit_text("Какая ткань?", reply_markup=kb(rows + [[BACK]]))
    elif kind == "tulle":
        rows = [[(f"{n} — {p:,} ₸/м".replace(",", " "), f"c:fab:{k}")] for k, (n, p) in TULLE.items()]
        await c.message.edit_text("Какой тюль?", reply_markup=kb(rows + [[BACK]]))
    else:
        name, price = SYSTEMS[kind]
        await state.set_state(Calc.curtain_size)
        await c.message.edit_text(
            f"{name} — {price:,} ₸ за м² окна.\n\nНапишите ширину и высоту окна, например: 1,2 на 1,5 (или 120 на 150 см)".replace(",", " ", 1)
        )
    await c.answer()


@router.callback_query(F.data.startswith("c:fab:"))
async def cb_curtain_fabric(c: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(c_fabric=c.data.split(":")[2])
    await c.message.edit_text(
        "Ширина карниза?",
        reply_markup=length_kb("c:w:", ["1.5", "2", "2.5", "3", "3.5", "4", "5", "6"]),
    )
    await c.answer()


async def _curtain_result(message: Message, state: FSMContext, width: float, height: float | None = None) -> None:
    data = await state.get_data()
    text, total = curtain_calc(data["c_kind"], data.get("c_fabric"), width, height)
    await state.update_data(last_quote=text, last_amount=total)
    await state.set_state(None)
    await message.answer(text, reply_markup=AFTER_QUOTE)


@router.callback_query(F.data.startswith("c:w:"))
async def cb_curtain_width(c: CallbackQuery, state: FSMContext) -> None:
    value = c.data.split(":")[2]
    if value == "other":
        await state.set_state(Calc.curtain_size)
        await c.message.answer("Напишите ширину карниза в метрах, например 3,2")
    else:
        await _curtain_result(c.message, state, float(value))
    await c.answer()


@router.message(Calc.curtain_size, F.text)
async def msg_curtain_size(m: Message, state: FSMContext) -> None:
    sizes = parse_sizes(m.text)
    kind = (await state.get_data()).get("c_kind")
    if kind in SYSTEMS:
        if len(sizes) < 2:
            await m.answer("Нужны два размера: ширина и высота окна, например 1,2 на 1,5")
            return
        await _curtain_result(m, state, sizes[0], sizes[1])
    else:
        if not sizes:
            await m.answer("Не понял размер 🙈 Напишите ширину карниза в метрах, например 3,2")
            return
        await _curtain_result(m, state, sizes[0])


# ---------- ЗАПИСЬ НА ЗАМЕР ----------

async def start_booking(message: Message, state: FSMContext) -> None:
    await state.set_state(Calc.book_address)
    await message.answer("📏 Запись на замер.\nНапишите адрес или район, куда приехать на замер:")


@router.callback_query(F.data == "m:book")
async def cb_book(c: CallbackQuery, state: FSMContext) -> None:
    await start_booking(c.message, state)
    await c.answer()


@router.message(Calc.book_address, F.text)
async def msg_book_address(m: Message, state: FSMContext) -> None:
    await state.update_data(b_address=m.text[:300])
    await state.set_state(None)
    today = date.today()
    days = [today + timedelta(days=i) for i in range(1, DAYS_AHEAD + 1)]
    rows, row = [], []
    for d in days:
        row.append((f"{WEEKDAYS[d.weekday()]} {d:%d.%m}", f"b:day:{d.isoformat()}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    await m.answer("Выберите удобный день:", reply_markup=kb(rows + [[BACK]]))


@router.callback_query(F.data.startswith("b:day:"))
async def cb_book_day(c: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(b_day=c.data.split(":", 2)[2])
    hours = [f"{h}:00" for h in WORK_HOURS]
    rows = [[(h, f"b:time:{h}") for h in hours[i:i + 3]] for i in range(0, len(hours), 3)]
    await c.message.edit_text("Удобное время (мы работаем с 9:00 до 18:00):", reply_markup=kb(rows + [[BACK]]))
    await c.answer()


def _db_book(tg_id: int, name: str, title: str, amount: int | None) -> tuple[int, str | None]:
    with session_scope() as s:
        client = crm.get_or_create_tg_client(s, tg_id, name)
        deal = crm.create_deal(s, client.id, title=title[:200], amount=Decimal(amount) if amount else None)
        return deal.id, client.phone


@router.callback_query(F.data.startswith("b:time:"))
async def cb_book_time(c: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    time_ = c.data.split(":", 2)[2]
    day = date.fromisoformat(data.get("b_day", date.today().isoformat()))
    day_txt = f"{WEEKDAYS[day.weekday()]} {day:%d.%m}"
    address = data.get("b_address", "—")
    quote = data.get("last_quote")
    u = c.from_user

    title = f"Замер {day_txt} {time_}, {address}"
    deal_id, phone = await asyncio.to_thread(_db_book, u.id, u.full_name, title, data.get("last_amount"))
    await state.update_data(last_quote=None, last_amount=None)

    await c.message.edit_text(
        f"✅ Заявка на замер №{deal_id} принята!\n"
        f"Когда: {day_txt}, {time_}\nАдрес: {address}\n\n"
        "Менеджер свяжется с вами, чтобы подтвердить время."
        + ("" if phone else "\n\nНажмите «📱 Поделиться номером» внизу, чтобы мы могли вам позвонить.")
    )
    await c.answer("Записали!")

    if ADMIN_CHAT_ID:
        contact = phone or (f"@{u.username}" if u.username else f"tg id {u.id}")
        await c.bot.send_message(
            ADMIN_CHAT_ID,
            f"🆕 Замер №{deal_id}\nКлиент: {u.full_name} ({contact})\n"
            f"Когда: {day_txt}, {time_}\nАдрес: {address}"
            + (f"\n\nРасчёт клиента:\n{quote}" if quote else ""),
        )
