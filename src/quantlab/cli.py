"""quantlab update | check | sql | compare"""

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

# Practice years: compare tries settings on these days only. 2025 and later
# are the exam: if we picked settings by looking at them, the exam would no
# longer tell us how the strategy does on data it has never seen.
PRACTICE_START = "2022-02-01"
PRACTICE_END = "2024-12-31"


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


def compare(db: duckdb.DuckDBPyConnection) -> list[tuple[int, str, int, float]]:
    """Backtest momentum over 7, 14 and 30 days on the practice years only.

    Returns (days, rule, total trades, final money) for each setting and rule.
    A signal for a day uses prices up to the day before, and a backtest day
    uses that day's close, so nothing after PRACTICE_END is ever used.
    """
    rows = []
    for days in (7, 14, 30):
        create_signals(db, days=days)
        db.execute(
            "DELETE FROM signals WHERE day < ? OR day > ?",
            [PRACTICE_START, PRACTICE_END],
        )
        create_backtest(db, fee=0.001)
        for rule, trades, money in db.execute(
            "SELECT rule, sum(trades), arg_max(money, day) "
            "FROM backtest GROUP BY rule ORDER BY rule"
        ).fetchall():
            rows.append((days, rule, int(trades), money))
    return rows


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
    commands.add_parser(
        "compare", help=f"backtest 7, 14 and 30 day momentum, {PRACTICE_START} to {PRACTICE_END}"
    )
    args = parser.parse_args()

    if args.command == "update":
        update(args.symbols, args.start, args.end)
    elif args.command == "check":
        db = connect()
        table = db.sql("FROM prices ORDER BY symbol, date").to_arrow_table()
        problems = prices.find_problems(table) + find_missing_coins(db)
        print("\n".join(problems) or "No problems found")
    elif args.command == "compare":
        print(f"Practice years only: {PRACTICE_START} to {PRACTICE_END}")
        print(f"{'days':>4}  {'rule':<4}  {'trades':>6}  {'money':>8}")
        for days, rule, trades, money in compare(connect()):
            print(f"{days:>4}  {rule:<4}  {trades:>6}  {money:>8.1f}")
    else:
        print(connect().sql(args.query))
