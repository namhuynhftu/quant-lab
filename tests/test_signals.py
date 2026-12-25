from datetime import date

import duckdb
import pytest

from quantlab.signals import create_signals


def test_create_signals():
    db = duckdb.connect()
    db.execute(
        "CREATE TABLE coins "
        "(coin_id INTEGER, symbol VARCHAR, first_day DATE, last_day DATE)"
    )
    db.execute(
        "INSERT INTO coins VALUES "
        "(1, 'AAA', '2024-01-01', '9999-12-31'), "
        "(2, 'BBB', '2024-01-01', '9999-12-31')"
    )
    db.execute("CREATE TABLE prices (symbol VARCHAR, date DATE, close DOUBLE)")
    closes = {"AAA": [100, 105, 110, 200], "BBB": [50, 45, 40, 90]}
    db.executemany(
        "INSERT INTO prices VALUES (?, ?, ?)",
        [
            (symbol, date(2024, 1, day), close)
            for symbol, series in closes.items()
            for day, close in enumerate(series, start=1)
        ],
    )
    # Both coins are in the universe every day.
    db.execute(
        "CREATE TABLE universe AS "
        "SELECT d.day, c.coin_id AS rank, c.coin_id, c.symbol, 1.0 AS avg_volume "
        "FROM (SELECT DISTINCT date AS day FROM prices) d CROSS JOIN coins c"
    )

    create_signals(db, days=2)

    def score(symbol, day):
        rows = db.execute(
            "SELECT score FROM signals WHERE symbol = ? AND day = ?", [symbol, day]
        ).fetchall()
        return rows[0][0] if rows else None

    # 4 Jan uses the 3 Jan close over the 1 Jan close. The 4 Jan close
    # (200 and 90) must not be used.
    assert score("AAA", date(2024, 1, 4)) == pytest.approx(0.10)  # 110 / 100 - 1
    assert score("BBB", date(2024, 1, 4)) == pytest.approx(-0.20)  # 40 / 50 - 1
    # 3 Jan would need the 31 Dec close, which does not exist.
    assert score("AAA", date(2024, 1, 3)) is None
