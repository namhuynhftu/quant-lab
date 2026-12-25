from datetime import date

import duckdb
import pytest

from quantlab.backtest import create_backtest


def make_db():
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
    closes = {"AAA": [100, 110, 99], "BBB": [50, 40, 44]}
    db.executemany(
        "INSERT INTO prices VALUES (?, ?, ?)",
        [
            (symbol, date(2024, 1, day), close)
            for symbol, series in closes.items()
            for day, close in enumerate(series, start=3)
        ],
    )
    db.execute(
        "CREATE TABLE signals "
        "(day DATE, coin_id INTEGER, symbol VARCHAR, signal VARCHAR, score DOUBLE)"
    )
    db.execute(
        "INSERT INTO signals VALUES "
        "('2024-01-04', 1, 'AAA', 'momentum', 0.10), "
        "('2024-01-04', 2, 'BBB', 'momentum', -0.20), "
        "('2024-01-05', 1, 'AAA', 'momentum', -0.05), "
        "('2024-01-05', 2, 'BBB', 'momentum', -0.10)"
    )
    return db


def money(db, rule, day):
    return db.execute(
        "SELECT money FROM backtest WHERE rule = ? AND day = ?", [rule, day]
    ).fetchone()[0]


def test_create_backtest():
    db = make_db()
    create_backtest(db, start=100)

    # A: AAA on 4 Jan (110 / 100), AAA again on 5 Jan (99 / 110).
    assert money(db, "A", date(2024, 1, 5)) == pytest.approx(99)
    # B: AAA on 4 Jan, then cash on 5 Jan because AAA's score is not > 0.
    assert money(db, "B", date(2024, 1, 5)) == pytest.approx(110)
    # No BTCUSDT in coins, so no BTC rule.
    rules = {r for (r,) in db.execute("SELECT DISTINCT rule FROM backtest").fetchall()}
    assert rules == {"A", "B"}


def test_missing_price_names_the_coin():
    db = make_db()
    db.execute("DELETE FROM prices WHERE symbol = 'AAA' AND date = '2024-01-05'")
    with pytest.raises(ValueError, match="AAA"):
        create_backtest(db)
