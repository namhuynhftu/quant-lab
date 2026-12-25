from datetime import date

import duckdb

from quantlab.universe import create_universe


def test_create_universe():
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
    db.execute("CREATE TABLE prices (symbol VARCHAR, date DATE, quote_volume DOUBLE)")
    volumes = {"AAA": [10, 10, 10, 10, 10], "BBB": [1, 1, 1, 1000, 1000]}
    db.executemany(
        "INSERT INTO prices VALUES (?, ?, ?)",
        [
            (symbol, date(2024, 1, day), volume)
            for symbol, series in volumes.items()
            for day, volume in enumerate(series, start=1)
        ],
    )

    create_universe(db, top_n=1, days=3)

    def picked(day):
        return db.execute(
            "SELECT symbol FROM universe WHERE day = ? ORDER BY rank", [day]
        ).fetchall()

    # 3 Jan: the window is 31 Dec - 2 Jan, and 31 Dec has no prices.
    assert picked(date(2024, 1, 3)) == []
    # 4 Jan: window 1-3 Jan. AAA averages 10, BBB 1. BBB's 1000 on the 4th
    # itself must not count.
    assert picked(date(2024, 1, 4)) == [("AAA",)]
    # 5 Jan: window 2-4 Jan. BBB averages (1 + 1 + 1000) / 3 = 334.
    assert picked(date(2024, 1, 5)) == [("BBB",)]
