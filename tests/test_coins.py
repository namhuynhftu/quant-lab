from datetime import date

import pytest

from quantlab.coins import find_coin


@pytest.mark.parametrize(
    "symbol, day, expected",
    [
        ("LUNAUSDT", date(2020, 8, 21), 1),  # first day of old LUNA
        ("LUNAUSDT", date(2022, 1, 1), 1),
        ("LUNAUSDT", date(2022, 5, 13), 1),  # last day of old LUNA
        ("LUNAUSDT", date(2022, 5, 20), None),  # in the gap between the two coins
        ("LUNAUSDT", date(2022, 5, 31), 2),  # first day of new LUNA
        ("LUNAUSDT", date(2019, 1, 1), None),  # before either coin existed
    ],
)
def test_find_coin(symbol, day, expected):
    assert find_coin(symbol, day) == expected


def test_unknown_symbol_raises():
    with pytest.raises(ValueError, match="HELLOUSDT"):
        find_coin("HELLOUSDT", date(2022, 1, 1))
