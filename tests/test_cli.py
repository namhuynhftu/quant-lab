import duckdb

from quantlab.cli import find_missing_coins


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
