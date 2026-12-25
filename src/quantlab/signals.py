"""Signals: one score per coin per day, using only prices from before that day."""

import duckdb


def create_signals(db: duckdb.DuckDBPyConnection, days: int = 7) -> None:
    """Create the table signals(day, coin_id, symbol, signal, score).

    momentum = close on (day - 1) / close on (day - 1 - days) - 1, for coins in
    the universe on that day. Prices are matched by coin_id, so two coins that
    share a symbol never mix. A coin missing either price gets no score.
    """
    days = int(days)  # formatted into the SQL below
    db.execute(
        f"""
        CREATE OR REPLACE TABLE signals AS
        WITH priced AS (       -- every price row, labelled with its coin
            SELECT c.coin_id, p.date, p.close
            FROM prices p
            JOIN coins c
              ON p.symbol = c.symbol AND c.first_day <= p.date AND p.date <= c.last_day
        )
        SELECT
            u.day,
            u.coin_id,
            u.symbol,
            'momentum' AS signal,
            recent.close / past.close - 1 AS score
        FROM universe u
        JOIN priced recent                  -- yesterday, never the day itself
          ON recent.coin_id = u.coin_id AND recent.date = u.day - 1
        JOIN priced past
          ON past.coin_id = u.coin_id AND past.date = u.day - 1 - {days}
        ORDER BY u.day, u.coin_id
        """
    )
