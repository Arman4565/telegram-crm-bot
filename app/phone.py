"""Приведение телефона к одному формату: +77011234567 (защита от дублей)."""
import re


def normalize_phone(raw: str) -> str:
    """
    '8 701 123-45-67'  -> '+77011234567'
    '+7 (701) 1234567' -> '+77011234567'
    '77011234567'      -> '+77011234567'  (так присылает WhatsApp)
    '7011234567'       -> '+77011234567'
    """
    digits = re.sub(r"\D", "", raw or "")

    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    elif len(digits) == 10 and digits.startswith("7"):
        digits = "7" + digits

    if not 10 <= len(digits) <= 15:
        raise ValueError(f"Некорректный номер телефона: {raw!r}")

    return "+" + digits
