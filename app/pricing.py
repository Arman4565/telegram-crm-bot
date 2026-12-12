"""
Точный расчёт цены кухни кодом (без ИИ), чтобы бот ВСЕГДА называл сумму.
Цены здесь должны совпадать с knowledge/03_kitchens.md.
"""
import re

# Цена для клиента за погонный метр, ₸
KITCHEN_PRICES = {
    "ldsp": ("ЛДСП, стандартный верх", 150_000),
    "tall": ("ЛДСП, верх до потолка / антресоль", 190_000),
    "mdf": ("корпус ЛДСП + крашеные фасады МДФ", 250_000),
}

FOOTER = "Точная цена — после замера."
CTA = "Если цена подходит — нажмите «📏 Записаться на замер», и мы договоримся о встрече."

_NUM = re.compile(r"(\d+(?:[.,]\d+)?)\s*(мм|см)?", re.IGNORECASE)


def _money(x: float) -> str:
    return f"{round(x):,}".replace(",", " ") + " ₸"


def _length_m(text: str) -> float | None:
    """Сумма всех длин в сообщении: «5 м», «2,5 и 1,8 м», «1850 мм», «250 см»."""
    values = []
    for num, unit in _NUM.findall(text):
        v = float(num.replace(",", "."))
        if unit.lower() == "мм":
            v /= 1000
        elif unit.lower() == "см":
            v /= 100
        if 0.3 <= v <= 15:
            values.append(v)
    if not values:
        return None
    total = round(sum(values), 2)
    return total if total <= 30 else None


def _materials(text: str) -> list[str]:
    t = text.lower()
    found = []
    if "мдф" in t or "краш" in t or "mdf" in t:
        found.append("mdf")
    if "потол" in t or "антрес" in t:
        found.append("tall")
    if "лдсп" in t and "tall" not in found:
        found.append("ldsp")
    return found or ["ldsp", "tall", "mdf"]


def kitchen_quote(text: str) -> str | None:
    """Вернёт готовый ответ с ценой, если в сообщении есть кухня и длина. Иначе None."""
    t = text.lower()
    if "кухн" not in t:
        return None
    length = _length_m(t)
    if length is None:
        return None

    shape = "угловая " if "углов" in t else "П-образная " if ("п-образ" in t or "п образ" in t) else "прямая " if "прям" in t else ""
    lines = [f"Ориентировочная цена: {shape}кухня {length:g} м".replace(".", ",")]
    for key in _materials(t):
        name, price = KITCHEN_PRICES[key]
        lines.append(f"• {name}: {length:g} м × {_money(price)} = от {_money(length * price)}".replace(".", ","))
    lines.append("Ящики, сушка, каменная столешница и встроенная техника считаются отдельно.")
    lines.append(CTA)
    lines.append(FOOTER)
    return "\n".join(lines)


# ================= ШТОРЫ =================
# Цены должны совпадать с knowledge/02_curtains.md

PORTIERE = {  # ₸ за погонный метр ткани
    "china": ("Портьера, китайская ткань", 3_000),
    "turkey": ("Портьера, турецкая ткань", 5_000),
    "europe": ("Портьера, европейская ткань", 15_000),
}
TULLE = {
    "eco": ("Тюль эконом", 2_000),
    "mid": ("Тюль средний", 3_500),
    "premium": ("Тюль премиум", 5_000),
}
SYSTEMS = {  # ₸ за м² окна
    "roll": ("Рулонные шторы", 25_000),
    "roman": ("Римские шторы", 37_000),
    "blinds": ("Жалюзи", 15_000),
}
ASSEMBLY = 2          # коэффициент сборки ткани
TIEBACKS = 7_000      # подхваты за пару
MOUNT_SMALL, MOUNT_BIG = 6_000, 10_000   # монтаж: до 4 м / шире 4 м


def _values_m(text: str) -> list[float]:
    """Все размеры из текста в метрах, по порядку. «120x150» и «120 на 150 см» тоже понимает."""
    t = text.lower().replace("×", "x").replace("х", "x")
    values = []
    for num, unit in _NUM.findall(t):
        v = float(num.replace(",", "."))
        if unit == "мм":
            v /= 1000
        elif unit == "см" or (v > 15 and v <= 500 and not unit):
            v /= 100
        if 0.2 <= v <= 15:
            values.append(round(v, 3))
    return values


def _fmt(v: float) -> str:
    return f"{v:g}".replace(".", ",")


def curtain_quote(text: str) -> str | None:
    t = text.lower()
    wants_portiere = "портьер" in t or ("штор" in t and not any(k in t for k in ("рулон", "римск", "тюль", "жалюз")))
    wants_tulle = "тюл" in t
    system = next((k for k, w in (("roll", "рулон"), ("roman", "римск"), ("blinds", "жалюз")) if w in t), None)
    if not (wants_portiere or wants_tulle or system):
        return None

    sizes = _values_m(t)
    if not sizes:
        return None

    lines = []
    if system:
        if len(sizes) < 2:
            return None  # нужны ширина и высота — пусть уточнит ИИ
        w, h = sizes[0], sizes[1]
        area = round(w * h, 2)
        name, price = SYSTEMS[system]
        lines.append(f"Ориентировочная цена: окно {_fmt(w)} × {_fmt(h)} м = {_fmt(area)} м²")
        lines.append(f"• {name}: {_fmt(area)} м² × {_money(price)} = от {_money(area * price)}")
    else:
        width = sizes[0]  # ширина карниза
        fabric = round(width * ASSEMBLY, 2)
        mount = MOUNT_SMALL if width <= 4 else MOUNT_BIG
        lines.append(f"Ориентировочная цена: карниз {_fmt(width)} м → ткани {_fmt(width)} × {ASSEMBLY} = {_fmt(fabric)} м")
        if wants_portiere:
            keys = [k for k, w in (("china", "кита"), ("turkey", "турец"), ("europe", "европ")) if w in t] or list(PORTIERE)
            for k in keys:
                name, price = PORTIERE[k]
                lines.append(f"• {name}: {_fmt(fabric)} м × {_money(price)} = {_money(fabric * price)}")
        if wants_tulle:
            keys = [k for k, w in (("eco", "эконом"), ("mid", "средн"), ("premium", "премиум")) if w in t] or list(TULLE)
            for k in keys:
                name, price = TULLE[k]
                lines.append(f"• {name}: {_fmt(fabric)} м × {_money(price)} = {_money(fabric * price)}")
        lines.append(f"• Монтаж (глажка и подвеска): {_money(mount)}")
        if "подхват" in t:
            lines.append(f"• Подхваты: {_money(TIEBACKS)} за пару")
        lines.append("Итог = выбранная ткань + монтаж. Цена включает пошив. Карниз — отдельно.")

    lines.append(CTA)
    lines.append(FOOTER)
    return "\n".join(lines)


def _price_list(text: str) -> str | None:
    """Размеров нет, но спрашивают про цены — даём прайс и просим размеры."""
    t = text.lower()
    asks_price = any(w in t for w in ("цен", "сколько", "стоит", "стоят", "прайс", "почём", "почем", "бага", "қанша"))
    if not asks_price:
        return None
    if "кухн" in t:
        lines = ["Цены на кухни за погонный метр:"]
        lines += [f"• {name} — от {_money(price)}" for name, price in KITCHEN_PRICES.values()]
        lines.append("Напишите длину кухни (для угловой — обе стены), и я сразу посчитаю.")
    elif any(k in t for k in ("штор", "тюл", "портьер", "рулон", "римск", "жалюз")):
        lines = ["Цены на шторы (с пошивом):"]
        lines += [f"• {name} — {_money(price)} за метр ткани" for name, price in PORTIERE.values()]
        lines += [f"• {name} — {_money(price)} за метр ткани" for name, price in TULLE.values()]
        lines += [f"• {name} — {_money(price)} за м² окна" for name, price in SYSTEMS.values()]
        lines.append(f"Ткани берём ширину карниза × {ASSEMBLY}. Монтаж {_money(MOUNT_SMALL)} (до 4 м) или {_money(MOUNT_BIG)} (шире).")
        lines.append("Напишите ширину карниза (для рулонных и римских — ширину и высоту окна), и я сразу посчитаю.")
    else:
        return None
    lines.append(FOOTER)
    return "\n".join(lines)


def price_quote(text: str) -> str | None:
    """Готовый ответ с ценой (кухня или шторы) или None, если посчитать нечего."""
    return kitchen_quote(text) or curtain_quote(text) or _price_list(text)


# ================= РАСЧЁТ ДЛЯ КНОПОК =================

SHAPES = {"straight": "Прямая", "corner": "Угловая", "u": "П-образная"}


def kitchen_calc(shape: str, material: str, length: float) -> tuple[str, int]:
    """Расчёт кухни по выбору кнопками. Возвращает (текст, сумма)."""
    name, price = KITCHEN_PRICES[material]
    total = round(length * price)
    text = (
        f"🍳 {SHAPES.get(shape, '')} кухня, {_fmt(length)} м\n"
        f"Материал: {name}\n\n"
        f"Ориентировочно: {_fmt(length)} м × {_money(price)} = от {_money(total)}\n"
        "Ящики, сушка, каменная столешница и встроенная техника — отдельно.\n\n"
        f"{FOOTER}"
    )
    return text, total


def curtain_calc(kind: str, fabric: str | None, width: float, height: float | None = None) -> tuple[str, int]:
    """Расчёт штор по выбору кнопками. kind: portiere / tulle / roll / roman / blinds."""
    if kind in SYSTEMS:
        name, price = SYSTEMS[kind]
        area = round(width * (height or 0), 2)
        total = round(area * price)
        text = (
            f"🪟 {name}\n"
            f"Окно {_fmt(width)} × {_fmt(height)} м = {_fmt(area)} м²\n\n"
            f"Ориентировочно: {_fmt(area)} м² × {_money(price)} = от {_money(total)}\n\n"
            f"{FOOTER}"
        )
        return text, total

    table = PORTIERE if kind == "portiere" else TULLE
    name, price = table[fabric]
    fabric_m = round(width * ASSEMBLY, 2)
    mount = MOUNT_SMALL if width <= 4 else MOUNT_BIG
    cloth = round(fabric_m * price)
    total = cloth + mount
    text = (
        f"🪟 {name}, карниз {_fmt(width)} м\n\n"
        f"Ткань: {_fmt(width)} × {ASSEMBLY} = {_fmt(fabric_m)} м × {_money(price)} = {_money(cloth)}\n"
        f"Монтаж (глажка и подвеска): {_money(mount)}\n"
        f"Итого ориентировочно: {_money(total)}\n"
        "Цена включает пошив. Карниз и подхваты (7 000 ₸ за пару) — отдельно.\n\n"
        f"{FOOTER}"
    )
    return text, total


def parse_sizes(text: str) -> list[float]:
    """Размеры из текста клиента в метрах («3», «2,5», «120 на 150 см»)."""
    return _values_m(text)
