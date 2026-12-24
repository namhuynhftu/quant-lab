"""Where the raw files live, and one HTTP GET."""

import urllib.error
import urllib.request

# The storage bucket behind https://data.binance.vision
BASE_URL = (
    "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
    "/data/spot/monthly/klines"
)


def month_url(symbol: str, month: str) -> str:
    """month_url("BTCUSDT", "2024-12") -> the zip for that month."""
    return f"{BASE_URL}/{symbol}/1d/{symbol}-1d-{month}.zip"


def checksum_url(symbol: str, month: str) -> str:
    """The file holding "<sha256>  <zip name>" for that zip."""
    return month_url(symbol, month) + ".CHECKSUM"


def fetch(url: str) -> tuple[int, bytes]:
    """Return (HTTP status, body). Error statuses are returned, not raised."""
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()
