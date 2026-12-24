"""quantlab update | check | sql"""

import argparse
from pathlib import Path

import duckdb

from quantlab import coins, prices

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
    return db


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
        table = connect().sql("FROM prices ORDER BY symbol, date").to_arrow_table()
        problems = prices.find_problems(table)
        print("\n".join(problems) or "No problems found")
    else:
        print(connect().sql(args.query))
