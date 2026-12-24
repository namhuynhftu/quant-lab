"""What a clean daily price table looks like.

Everything after step 1 reads this table and nothing else, so another market
(Vietnam, US) only needs its own loader that produces the same columns.
"""

import pyarrow as pa

PRICES = pa.schema(
    [
        ("symbol", pa.string()),
        ("date", pa.date32()),  # the UTC day the bar covers
        ("open", pa.float64()),
        ("high", pa.float64()),
        ("low", pa.float64()),
        ("close", pa.float64()),
        ("volume", pa.float64()),  # units traded
        ("quote_volume", pa.float64()),  # money traded, in USDT
    ]
)
