import datetime as dt
import hashlib
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from quantlab import contract, prices

DATA = Path(__file__).parent / "data"
BTC_2024_12 = DATA / "BTCUSDT-1d-2024-12.zip"
BTC_2025_01 = DATA / "BTCUSDT-1d-2025-01.zip"
LUNA_2022_05 = DATA / "LUNAUSDT-1d-2022-05.zip"


class FakeServer:
    """Serves one real zip. Can fail first, or send a damaged file."""

    def __init__(self, status=200, failures=0, damaged=False):
        self.status, self.failures, self.damaged = status, failures, damaged
        self.calls = 0

    def __call__(self, url):
        self.calls += 1
        if self.failures:
            self.failures -= 1
            return 503, b"busy"
        if self.status != 200:
            return self.status, b"error"
        body = BTC_2024_12.read_bytes()
        if url.endswith(".CHECKSUM"):
            return 200, f"{hashlib.sha256(body).hexdigest()}  file.zip".encode()
        return 200, body[:-10] if self.damaged else body


def download(tmp_path, server):
    return prices.download_month(
        "BTCUSDT", "2024-12", tmp_path, fetch=server, retry_wait=0
    )


def bars(*rows):
    """Rows of (date, open, high, low, close) as a price table."""
    return pa.Table.from_pylist(
        [
            dict(symbol="X", date=dt.date.fromisoformat(d), open=o, high=h, low=l,
                 close=c, volume=1.0, quote_volume=1.0)
            for d, o, h, l, c in rows
        ],
        schema=contract.PRICES,
    )


# Part A: download


def test_a_saves_the_file(tmp_path):
    path = download(tmp_path, FakeServer())
    assert path == tmp_path / "BTCUSDT" / "2024-12.zip"
    assert path.read_bytes() == BTC_2024_12.read_bytes()


def test_a_does_not_download_twice(tmp_path):
    server = FakeServer()
    download(tmp_path, server)
    calls = server.calls
    download(tmp_path, server)
    assert server.calls == calls


def test_a_missing_month_is_none(tmp_path):
    assert download(tmp_path, FakeServer(status=404)) is None


def test_a_retries_when_the_server_is_busy(tmp_path):
    assert download(tmp_path, FakeServer(failures=2)).exists()


def test_a_gives_up_when_the_server_stays_down(tmp_path):
    server = FakeServer(status=503)
    with pytest.raises(Exception) as error:
        download(tmp_path, server)
    assert not isinstance(error.value, NotImplementedError)
    assert server.calls == 3


def test_a_rejects_a_damaged_file(tmp_path):
    with pytest.raises(ValueError):
        download(tmp_path, FakeServer(damaged=True))
    assert not (tmp_path / "BTCUSDT" / "2024-12.zip").exists()


# Part B: parse


def test_b_matches_the_contract():
    table = prices.parse_month(BTC_2024_12, "BTCUSDT")
    assert table.schema.equals(contract.PRICES)
    assert table.num_rows == 31
    assert table.to_pylist()[0] == {
        "symbol": "BTCUSDT",
        "date": dt.date(2024, 12, 1),
        "open": 96407.99,
        "high": 97836.0,
        "low": 95693.88,
        "close": 97185.18,
        "volume": 16938.60452,
        "quote_volume": 1641327626.6062206,
    }


def test_b_dates_are_right_in_2025_too():
    dates = prices.parse_month(BTC_2025_01, "BTCUSDT")["date"].to_pylist()
    assert dates == [dt.date(2025, 1, day) for day in range(1, 32)]


# Part C: store


def test_c_round_trips(tmp_path):
    table = bars(("2024-01-01", 1.0, 2.0, 0.5, 1.5))
    path = prices.write_month(table, "X", "2024-01", tmp_path)
    assert path == tmp_path / "X" / "2024-01.parquet"
    assert pq.ParquetFile(path).read().equals(table)


def test_c_running_twice_keeps_one_copy(tmp_path):
    table = bars(("2024-01-01", 1.0, 2.0, 0.5, 1.5))
    for _ in range(2):
        prices.write_month(table, "X", "2024-01", tmp_path)
    files = [f for f in tmp_path.rglob("*") if f.is_file()]
    assert len(files) == 1
    assert pq.ParquetFile(files[0]).read().num_rows == 1


# Part D: check


def test_d_clean_data_has_no_problems():
    good = bars(("2024-01-01", 1.0, 2.0, 0.5, 1.5), ("2024-01-02", 1.5, 2.0, 1.0, 1.2))
    assert prices.find_problems(good) == []


@pytest.mark.parametrize(
    "second_row, kind, date",
    [
        (("2024-01-01", 1.0, 2.0, 0.5, 1.5), "duplicate", "2024-01-01"),
        (("2024-01-02", 1.0, 0.4, 0.5, 0.45), "bad range", "2024-01-02"),
        (("2024-01-02", 1.0, 2.0, 0.5, 9.0), "bad range", "2024-01-02"),
        (("2024-01-05", 1.0, 2.0, 0.5, 1.5), "gap", "2024-01-05"),
    ],
)
def test_d_finds_each_problem(second_row, kind, date):
    table = bars(("2024-01-01", 1.0, 2.0, 0.5, 1.5), second_row)
    (problem,) = prices.find_problems(table)
    assert kind in problem and date in problem and "X" in problem


def test_d_finds_the_luna_gap():
    table = prices.parse_month(LUNA_2022_05, "LUNAUSDT")
    (problem,) = prices.find_problems(table)
    assert "gap" in problem and "2022-05-31" in problem
