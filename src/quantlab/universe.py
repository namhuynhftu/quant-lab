"""Which coins could I trade on each day? The most traded ones, judged only
on what was known before that day."""

import duckdb


def create_universe(db: duckdb.DuckDBPyConnection, top_n: int = 3, days: int = 30) -> None:
    """Create the table universe(day, rank, coin_id, symbol, avg_volume).

    avg_volume uses quote_volume from day - days to day - 1, never the day itself.
    A coin needs prices on all of those days, and it must be listed in coins on
    the day. Each day keeps the top_n coins; ties go to the smaller coin_id.
    """
    top_n, days = int(top_n), int(days)  # formatted into the SQL below
    db.execute(
        f"""
        CREATE OR REPLACE TABLE universe AS
        WITH priced AS (       -- every price row, labelled with its coin
            SELECT c.coin_id, p.date, p.quote_volume
            FROM prices p
            JOIN coins c
              ON p.symbol = c.symbol AND c.first_day <= p.date AND p.date <= c.last_day
        ),
        candidates AS (        -- each day, the coins listed on that day
            SELECT d.day, c.coin_id, c.symbol
            FROM (SELECT DISTINCT date AS day FROM prices) d
            JOIN coins c ON c.first_day <= d.day AND d.day <= c.last_day
        ),
        scored AS (            -- average over the days before, never the day itself
            SELECT k.day, k.coin_id, k.symbol, avg(w.quote_volume) AS avg_volume
            FROM candidates k
            JOIN priced w
              ON w.coin_id = k.coin_id
             AND w.date >= k.day - {days}
             AND w.date <= k.day - 1
            GROUP BY k.day, k.coin_id, k.symbol
            HAVING count(DISTINCT w.date) = {days}   -- prices on all of those days
        ),
        ranked AS (
            SELECT *, row_number() OVER (
                PARTITION BY day ORDER BY avg_volume DESC, coin_id
            ) AS "rank"
            FROM scored
        )
        SELECT day, "rank", coin_id, symbol, avg_volume
        FROM ranked
        WHERE "rank" <= {top_n}
        ORDER BY day, "rank"
        """
    )
