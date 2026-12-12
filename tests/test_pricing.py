"""Тесты расчёта цен: кухни, шторы, разбор размеров из текста клиента."""
import pytest

from app.pricing import (
    FOOTER,
    curtain_calc,
    curtain_quote,
    kitchen_calc,
    kitchen_quote,
    parse_sizes,
    price_quote,
)


# ---------- разбор размеров ----------

@pytest.mark.parametrize(
    "text, expected",
    [
        ("3", [3.0]),
        ("3,7 м", [3.7]),
        ("2,5 и 1,8 м", [2.5, 1.8]),
        ("120 на 150 см", [1.2, 1.5]),
        ("120х150", [1.2, 1.5]),
    ],
)
def test_parse_sizes(text, expected):
    assert parse_sizes(text) == pytest.approx(expected)


# ---------- кухни: кнопки ----------

@pytest.mark.parametrize(
    "material, length, total",
    [("ldsp", 3, 450_000), ("tall", 4.3, 817_000), ("mdf", 5, 1_250_000)],
)
def test_kitchen_calc_totals(material, length, total):
    text, amount = kitchen_calc("straight", material, length)
    assert amount == total
    assert FOOTER in text


# ---------- кухни: свободный текст ----------

def test_kitchen_quote_mdf_only():
    reply = kitchen_quote("сколько 5 метров кухни из фасада с МДФ")
    assert "1 250 000 ₸" in reply
    assert "150 000" not in reply          # показан только выбранный материал
    assert reply.endswith(FOOTER)


def test_kitchen_quote_corner_sums_walls():
    reply = kitchen_quote("угловая кухня 2,5 и 1,8 м до потолка")
    assert "4,3 м" in reply
    assert "817 000 ₸" in reply


def test_kitchen_quote_millimetres():
    assert "1,85 м" in kitchen_quote("кухня 1850 мм лдсп")


def test_kitchen_quote_without_material_shows_all_three():
    reply = kitchen_quote("кухня 3 метра")
    for total in ("450 000", "570 000", "750 000"):
        assert total in reply


def test_kitchen_quote_needs_length():
    assert kitchen_quote("сколько стоит кухня?") is None


# ---------- шторы ----------

def test_curtain_portiere_with_mount():
    text, total = curtain_calc("portiere", "turkey", 3)
    assert total == 6 * 5_000 + 6_000          # ткань × 2 + монтаж до 4 м
    assert FOOTER in text


def test_curtain_wide_cornice_costs_more_to_mount():
    _, narrow = curtain_calc("tulle", "eco", 4)
    _, wide = curtain_calc("tulle", "eco", 4.5)
    assert wide - narrow == 9 * 2_000 - 8 * 2_000 + (10_000 - 6_000)


def test_curtain_roman_by_area():
    _, total = curtain_calc("roman", None, 1.2, 1.5)
    assert total == 66_600


def test_curtain_quote_free_text():
    reply = curtain_quote("римские 120х150 см")
    assert "66 600 ₸" in reply


def test_roll_blinds_need_two_sizes():
    assert curtain_quote("рулонная штора 1.4 м") is None


# ---------- общий вход ----------

def test_price_list_when_no_sizes():
    reply = price_quote("сколько стоят шторы?")
    assert "Напишите ширину карниза" in reply


def test_small_talk_is_not_priced():
    assert price_quote("привет") is None
