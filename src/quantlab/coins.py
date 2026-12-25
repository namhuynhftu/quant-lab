"""Step 2: one symbol can mean different coins at different times.

LUNAUSDT was the old LUNA until it collapsed in May 2022; later a new coin
started trading under the same symbol. A coin_id tells them apart.
"""

from datetime import date

STILL_TRADING = date(9999, 12, 31)

# coin_id, symbol, first_day, last_day
COINS = [
    (1, "LUNAUSDT", date(2020, 8, 21), date(2022, 5, 13)),
    (2, "LUNAUSDT", date(2022, 5, 31), STILL_TRADING),
    # FTT: two rows, same coin_id on purpose. It is the same token, but nobody
    # could trade it on Binance between these two periods.
    (3, "FTTUSDT", date(2019, 12, 20), date(2022, 11, 15)),
    (3, "FTTUSDT", date(2023, 9, 22), STILL_TRADING),
    (4, "BTCUSDT", date(2017, 8, 17), STILL_TRADING),
    (5, "ETHUSDT", date(2017, 8, 17), STILL_TRADING),
    (6, "BNBUSDT", date(2017, 11, 6), STILL_TRADING),
    (7, "SOLUSDT", date(2020, 8, 11), STILL_TRADING),
    (8, "ADAUSDT", date(2018, 4, 17), STILL_TRADING),
]


def find_coin(symbol: str, day: date) -> int | None:
    """Return the coin_id that traded as `symbol` on `day`.

    None if the symbol is known but no coin used it that day.
    ValueError if the symbol is not in the table at all.
    """
    rows = [row for row in COINS if row[1] == symbol]
    if not rows:
        raise ValueError(f"Unknown symbol: {symbol}")
    for coin_id, _, first_day, last_day in rows:
        if first_day <= day <= last_day:
            return coin_id
    return None
