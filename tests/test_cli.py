from datetime import date, timedelta

import duckdb

from quantlab.cli import PRACTICE_END, compare, find_missing_coins


def test_find_missing_coins():
    db = duckdb.connect()
    db.execute(
        "CREATE TABLE coins "
        "(coin_id INTEGER, symbol VARCHAR, first_day DATE, last_day DATE)"
    )
    db.execute(
        "INSERT INTO coins VALUES "
        "(1, 'AAA', '2024-01-01', '2024-01-31'), "
        "(2, 'CCC', '2024-01-01', '2024-01-31')"
    )
    db.execute("CREATE TABLE prices (symbol VARCHAR, date DATE)")
    db.execute(
        "INSERT INTO prices VALUES "
        "('AAA', '2024-01-10'), "  # covered by coin 1: no problem
        "('BBB', '2024-01-10'), "  # symbol not in coins at all
        "('CCC', '2024-02-01')"  # symbol known, but date after last_day
    )

    assert find_missing_coins(db) == [
        "BBB: 1 days with no coin in the coins table",
        "CCC: 1 days with no coin in the coins table",
    ]


def test_compare_never_uses_the_exam_years():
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
    # Prices run from November 2024 well into the exam years.
    db.execute("CREATE TABLE prices (symbol VARCHAR, date DATE, close DOUBLE)")
    days = [date(2024, 11, 1) + timedelta(n) for n in range(100)]
    db.executemany(
        "INSERT INTO prices VALUES (?, ?, ?)",
        [("AAA", d, 100.0 + n) for n, d in enumerate(days)]
        + [("BBB", d, 100.0 + (n % 5)) for n, d in enumerate(days)],
    )
    # Both coins are in the universe every day.
    db.execute(
        "CREATE TABLE universe AS "
        "SELECT d.day, c.coin_id AS rank, c.coin_id, c.symbol, 1.0 AS avg_volume "
        "FROM (SELECT DISTINCT date AS day FROM prices) d CROSS JOIN coins c"
    )
    assert db.execute("SELECT max(date) FROM prices").fetchone()[0] > date.fromisoformat(PRACTICE_END)

    rows = compare(db)

    assert rows  # the practice years did produce results
    last_day = db.execute("SELECT max(day) FROM backtest").fetchone()[0]
    assert last_day <= date.fromisoformat(PRACTICE_END)
