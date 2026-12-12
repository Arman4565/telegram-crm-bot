"""Тесты нормализации телефона: защита от дублей клиентов."""
import pytest

from app.phone import normalize_phone


@pytest.mark.parametrize(
    "raw",
    ["8 701 123-45-67", "+7 (701) 1234567", "77011234567", "7011234567", "8(701)123 45 67"],
)
def test_all_formats_give_one_number(raw):
    assert normalize_phone(raw) == "+77011234567"


@pytest.mark.parametrize("raw", ["", "123", "abc", "+7 701"])
def test_bad_numbers_are_rejected(raw):
    with pytest.raises(ValueError):
        normalize_phone(raw)
