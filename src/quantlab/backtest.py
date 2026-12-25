"""Backtest: follow simple rules on the signals and track the money each day."""

import duckdb
import pyarrow as pa

SCHEMA = pa.schema(
    [
        ("rule", pa.string()),
        ("day", pa.date32()),
        ("coin_id", pa.int32()),
        ("symbol", pa.string()),
        ("trades", pa.int32()),
        ("profit", pa.float64()),
        ("money", pa.float64()),
    ]
)


def create_backtest(
    db: duckdb.DuckDBPyConnection, start: float = 100, fee: float = 0
) -> None:
    """Create the table backtest(rule, day, coin_id, symbol, trades, profit, money).

    For each day in signals:
      A    holds the coin with the highest momentum score (ties: smaller coin_id)
      B    holds the same coin only if its score > 0, otherwise cash
      BTC  holds BTCUSDT (left out if BTCUSDT is not in coins)
    profit = close on day / close on day - 1 - 1, matched by coin_id.
    The signal for a day only uses prices up to day - 1, so holding the coin
    from the close of day - 1 to the close of day never looks ahead.

    trades counts changes from the day before (every rule starts in cash):
    0 for the same coin_id, 1 between cash and a coin, 2 from one coin to another.
    money = money of the day before * (1 - fee) ** trades * (1 + profit).
    """
    rows = db.execute(
        """
        WITH priced AS (       -- every price row, labelled with its coin
            SELECT c.coin_id, p.date, p.close
            FROM prices p
            JOIN coins c
              ON p.symbol = c.symbol AND c.first_day <= p.date AND p.date <= c.last_day
        ),
        best AS (              -- the highest momentum score each day
            SELECT day, coin_id, symbol, score
            FROM signals
            WHERE signal = 'momentum'
            QUALIFY row_number() OVER (PARTITION BY day ORDER BY score DESC, coin_id) = 1
        ),
        holdings AS (
            SELECT 'A' AS rule, day, coin_id, symbol FROM best
            UNION ALL
            SELECT 'B', day,
                   CASE WHEN score > 0 THEN coin_id END,
                   CASE WHEN score > 0 THEN symbol END
            FROM best
            UNION ALL
            SELECT 'BTC', d.day, c.coin_id, c.symbol
            FROM (SELECT DISTINCT day FROM signals) d
            JOIN coins c
              ON c.symbol = 'BTCUSDT' AND c.first_day <= d.day AND d.day <= c.last_day
        )
        SELECT h.rule, h.day, h.coin_id, h.symbol, today.close, yesterday.close
        FROM holdings h
        LEFT JOIN priced today
          ON today.coin_id = h.coin_id AND today.date = h.day
        LEFT JOIN priced yesterday
          ON yesterday.coin_id = h.coin_id AND yesterday.date = h.day - 1
        ORDER BY h.rule, h.day
        """
    ).fetchall()

    money: dict[str, float] = {}
    held: dict[str, int | None] = {}  # coin_id held the day before; None = cash
    result = []
    for rule, day, coin_id, symbol, close, previous in rows:
        before = held.get(rule)  # every rule starts in cash
        if coin_id == before:
            trades = 0
        elif before is None or coin_id is None:
            trades = 1  # cash to a coin, or a coin to cash
        else:
            trades = 2  # sell one coin, buy another
        held[rule] = coin_id

        if coin_id is None:  # cash
            profit = 0.0
        elif close is None or previous is None:
            raise ValueError(
                f"Rule {rule} holds {symbol} (coin_id {coin_id}) on {day}, "
                f"but its close on {day} or the day before is missing"
            )
        else:
            profit = close / previous - 1
        money[rule] = money.get(rule, start) * (1 - fee) ** trades * (1 + profit)
        result.append((rule, day, coin_id, symbol, trades, profit, money[rule]))

    table = pa.Table.from_pylist(
        [dict(zip(SCHEMA.names, row)) for row in result], schema=SCHEMA
    )
    db.register("backtest_rows", table)
    db.execute("CREATE OR REPLACE TABLE backtest AS FROM backtest_rows")
    db.unregister("backtest_rows")
