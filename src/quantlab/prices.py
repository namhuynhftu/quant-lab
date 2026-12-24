"""Step 1: you write this file. The README explains each part.

Work top to bottom, running one group of tests at a time.
"""

import hashlib
import os
import tempfile
import time
import zipfile
from collections.abc import Callable
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as csv
import pyarrow.parquet as pq

from quantlab import contract
from quantlab.source import checksum_url, month_url
from quantlab.source import fetch as http_fetch

Fetch = Callable[[str], tuple[int, bytes]]

TRIES = 3


# --------------------------------------------------------------------------- #
# Shared helper: write a file so it is either fully there or not there at all.
# --------------------------------------------------------------------------- #


def _atomic_write(path: Path, write: Callable[[Path], None]) -> None:
    """Call write(tmp) on a temporary file next to path, then rename it into place.

    The rename is atomic on the same filesystem, so a crash halfway never leaves
    a half-written file at `path` that a later run would mistake for a finished one.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        write(tmp)
        os.replace(tmp, path)  # replaces an existing file, also on Windows
    finally:
        tmp.unlink(missing_ok=True)


# --------------------------------------------------------------------------- #
# Part A: download
# --------------------------------------------------------------------------- #


def _get(url: str, fetch: Fetch, retry_wait: float) -> bytes | None:
    """GET with retries on 5xx. Returns None on 404, raises on anything else."""
    for attempt in range(1, TRIES + 1):
        status, body = fetch(url)
        if status == 200:
            return body
        if status == 404:
            return None
        if 500 <= status < 600 and attempt < TRIES:
            time.sleep(retry_wait)
            continue
        raise RuntimeError(f"GET {url} failed with HTTP {status} after {attempt} tries")
    raise AssertionError("unreachable")


def download_month(
    symbol: str,
    month: str,
    raw_dir: Path,
    fetch: Fetch = http_fetch,
    retry_wait: float = 1.0,
) -> Path | None:
    """Save one month's zip as raw_dir/<symbol>/<month>.zip and return its path.

    - Already saved: return the path without calling fetch.
    - 404: the coin did not trade that month. Return None.
    - 5xx: wait retry_wait seconds and try again, 3 tries in total, then raise.
    - The zip's SHA-256 differs from the CHECKSUM file: raise ValueError and
      leave nothing at the final path.
    """
    path = Path(raw_dir) / symbol / f"{month}.zip"
    if path.exists():
        # Safe to trust: only a verified, fully written file ever gets this name.
        return path

    body = _get(month_url(symbol, month), fetch, retry_wait)
    if body is None:
        return None

    checksum = _get(checksum_url(symbol, month), fetch, retry_wait)
    if checksum is None:
        raise ValueError(f"{symbol} {month}: zip exists but its CHECKSUM file does not")
    expected = checksum.decode().split()[0].lower()
    actual = hashlib.sha256(body).hexdigest()
    if actual != expected:
        raise ValueError(f"{symbol} {month}: SHA-256 {actual} != expected {expected}")

    _atomic_write(path, lambda tmp: tmp.write_bytes(body))
    return path


# --------------------------------------------------------------------------- #
# Part B: parse
# --------------------------------------------------------------------------- #

# The CSV has 12 columns and no header. We keep the ones the contract needs.
_COLUMNS = [
    "open_time", "open", "high", "low", "close", "volume",
    "close_time", "quote_volume", "trades", "taker_base", "taker_quote", "ignore",
]
_TYPES = {"open_time": pa.int64(), **{c: pa.float64() for c in
          ["open", "high", "low", "close", "volume", "quote_volume"]}}

# Binance switched open_time from milliseconds (13 digits) to microseconds
# (16 digits) in January 2025. Any value above this is clearly microseconds:
# 10**14 ms would be the year 5138.
_MICROSECOND_THRESHOLD = 10**14


def parse_month(zip_path: Path, symbol: str) -> pa.Table:
    """Turn one raw zip into a table that matches contract.PRICES exactly.

    The CSV has no header. Its columns are: open time, open, high, low, close,
    volume, close time, quote volume, and four more that you can ignore.
    """
    with zipfile.ZipFile(zip_path) as archive:
        (member,) = [n for n in archive.namelist() if n.endswith(".csv")]
        with archive.open(member) as f:
            raw = csv.read_csv(
                f,
                read_options=csv.ReadOptions(column_names=_COLUMNS),
                convert_options=csv.ConvertOptions(
                    column_types=_TYPES, include_columns=list(_TYPES)
                ),
            )

    open_time = raw["open_time"]
    in_micros = pc.greater(open_time, _MICROSECOND_THRESHOLD)
    millis = pc.if_else(in_micros, pc.divide(open_time, 1000), open_time)
    days = pc.divide(millis, 86_400_000)  # integer division: ms -> whole days since epoch
    dates = pc.cast(days, pa.int32()).cast(pa.date32())

    return pa.table(
        {
            "symbol": pa.array([symbol] * raw.num_rows, pa.string()),
            "date": dates,
            "open": raw["open"],
            "high": raw["high"],
            "low": raw["low"],
            "close": raw["close"],
            "volume": raw["volume"],
            "quote_volume": raw["quote_volume"],
        },
        schema=contract.PRICES,
    )


# --------------------------------------------------------------------------- #
# Part C: store
# --------------------------------------------------------------------------- #


def write_month(table: pa.Table, symbol: str, month: str, lake_dir: Path) -> Path:
    """Write lake_dir/<symbol>/<month>.parquet and return its path.

    Running it twice must leave one copy of the data, not two.
    """
    # One file per (symbol, month), with a fixed name: a second run overwrites
    # the same file instead of appending, so re-running is always safe.
    path = Path(lake_dir) / symbol / f"{month}.parquet"
    table = table.cast(contract.PRICES)
    _atomic_write(path, lambda tmp: pq.write_table(table, tmp))
    return path


# --------------------------------------------------------------------------- #
# Part D: check
# --------------------------------------------------------------------------- #


def find_problems(table: pa.Table) -> list[str]:
    """Describe everything suspicious in a price table, one string per problem.

    Each string contains the symbol, the date (YYYY-MM-DD) and one of:
    "duplicate"  the same symbol and date appears twice
    "bad range"  high is below low, or open/close is outside low..high
    "gap"        days are missing before this date
    """
    rows = table.sort_by([("symbol", "ascending"), ("date", "ascending")]).to_pylist()
    problems = []
    previous = None
    for row in rows:
        symbol, date = row["symbol"], row["date"]
        lo, hi = row["low"], row["high"]

        if hi < lo or not (lo <= row["open"] <= hi) or not (lo <= row["close"] <= hi):
            problems.append(
                f"{symbol} {date}: bad range "
                f"(open={row['open']} high={hi} low={lo} close={row['close']})"
            )

        if previous is not None and previous["symbol"] == symbol:
            step = (date - previous["date"]).days
            if step == 0:
                problems.append(f"{symbol} {date}: duplicate")
            elif step > 1:
                problems.append(
                    f"{symbol} {date}: gap of {step - 1} missing day(s) "
                    f"after {previous['date']}"
                )
        previous = row
    return problems
