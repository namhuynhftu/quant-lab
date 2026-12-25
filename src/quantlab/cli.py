"""quantlab update | check | sql"""

import argparse
from pathlib import Path

import duckdb

from quantlab import coins, prices
from quantlab.backtest import create_backtest
from quantlab.signals import create_signals
from quantlab.universe import create_universe

RAW = Path("data/raw")
LAKE = Path("data/lake")
SYMBOLS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "LUNAUSDT", "FTTUSDT"]


def months(start: str, end: str) -> list[str]:
    year, month = map(int, start.split("-"))
    result = []
    while (current := f"{year}-{month:02}") <= end:
        result.append(current)
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return result


def connect() -> duckdb.DuckDBPyConnection:
    if not any(LAKE.glob("*/*.parquet")):
        raise SystemExit("No prices yet. Run: uv run quantlab update")
    db = duckdb.connect()
    db.execute(f"CREATE VIEW prices AS FROM read_parquet('{LAKE}/*/*.parquet')")
    db.execute(
        "CREATE TABLE coins "
        "(coin_id INTEGER, symbol VARCHAR, first_day DATE, last_day DATE)"
    )
    db.executemany("INSERT INTO coins VALUES (?, ?, ?, ?)", coins.COINS)
    create_universe(db)
    create_signals(db)
    create_backtest(db, fee=0.001)
    return db


def find_missing_coins(db: duckdb.DuckDBPyConnection) -> list[str]:
    """One string per symbol that has prices on days no coin covers."""
    rows = db.sql(
        """
        SELECT p.symbol, count(*) AS days
        FROM prices p
        LEFT JOIN coins c
          ON p.symbol = c.symbol AND c.first_day <= p.date AND p.date <= c.last_day
        WHERE c.coin_id IS NULL
        GROUP BY p.symbol
        ORDER BY p.symbol
        """
    ).fetchall()
    return [f"{symbol}: {days} days with no coin in the coins table" for symbol, days in rows]


def update(symbols: list[str], start: str, end: str) -> None:
    for symbol in symbols:
        saved = 0
        for month in months(start, end):
            raw = prices.download_month(symbol, month, RAW)
            if raw is not None:
                table = prices.parse_month(raw, symbol)
                prices.write_month(table, symbol, month, LAKE)
                saved += 1
        print(f"{symbol}: {saved} months")


def main() -> None:
    parser = argparse.ArgumentParser(prog="quantlab")
    commands = parser.add_subparsers(dest="command", required=True)
    cmd = commands.add_parser("update", help="download and store prices")
    cmd.add_argument("symbols", nargs="*", default=SYMBOLS)
    cmd.add_argument("--start", default="2022-01", help="first month, YYYY-MM")
    cmd.add_argument("--end", default="2026-11", help="last month, YYYY-MM")
    commands.add_parser("check", help="list problems in the stored prices")
    cmd = commands.add_parser("sql", help="query the prices table")
    cmd.add_argument("query")
    args = parser.parse_args()

    if args.command == "update":
        update(args.symbols, args.start, args.end)
    elif args.command == "check":
        db = connect()
        table = db.sql("FROM prices ORDER BY symbol, date").to_arrow_table()
        problems = prices.find_problems(table) + find_missing_coins(db)
        print("\n".join(problems) or "No problems found")
    else:
        print(connect().sql(args.query))
