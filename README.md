# quant-lab

A small personal version of a quant research platform: it stores market prices,
turns ideas into signals, and tests honestly whether they would have made money.
You build it one step at a time, and each step leaves you with something you can use.

## Step 1: your own price database

You write `src/quantlab/prices.py`. The rest of step 1 (file locations, the
command line, the tests) is done. You need [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run pytest -k test_a      # then test_b, test_c, test_d
```

| Part | You write | What you learn |
|---|---|---|
| A | `download_month` | Retries, checksums, and pipelines that are safe to run again |
| B | `parse_month` | Typed columns with Arrow, and a source that changes its format |
| C | `write_month` | Parquet, and why writing twice must not duplicate data |
| D | `find_problems` | Checking data before you trust it |

Hints, if you get stuck:

- **A:** write to a temporary name, then rename it. A crash halfway then never
  leaves a file that looks finished.
- **B:** `pyarrow.csv.read_csv` can read from an open zip member. If the 2025 test
  fails, print the first column of both BTC files and count the digits.
- **D:** sort by symbol and date, then compare each row with the one before it.
  Compare only rows of the same symbol.

When all the tests pass, use it for real:

```
uv run quantlab update
uv run quantlab check
uv run quantlab sql "SELECT symbol, min(date), max(date), count(*) FROM prices GROUP BY symbol"
```

The first `update` takes several minutes, because it fetches about 700 small files one
at a time. Later runs reuse the files you already have.

**Then look into LUNAUSDT.** `check` reports a gap ending 2022-05-31. Query the
closing price on each side of it. What daily return would a backtest see, and did
anyone really earn it? Write down how you would fix it, because step 2 starts there.

## The steps after that

| Step | You can then | Tools and ideas it brings in |
|---|---|---|
| 2. Trustworthy history | Ask "which coins could I have traded on this day?" | Point-in-time data, dead coins, reused tickers, basic Kimball |
| 3. Signals | Write an idea as a short formula and get a score per coin per day | Cross-sectional ranking, momentum and reversal, code design patterns |
| 4. Backtest | See profit after trading costs, without looking into the future | Portfolio weights, turnover, Sharpe ratio, out-of-sample tests |
| 5. Runs by itself | Wake up to fresh data and signals | Docker, GitHub Actions, then Airflow |
| 6. In the cloud | Keep the data in S3 and query it from anywhere | S3, access control, cost limits, Iceberg |
| 7. Many ideas | Test hundreds of signals and keep the few that hold up | Parallel runs, overfitting, combining signals; Spark only if one machine is too slow |

## Why crypto first

The files are free, need no account, and still include coins that collapsed, such
as LUNA and FTT. Free stock data often drops dead companies, which makes backtests
look better than they were. Later steps read only the table in
`src/quantlab/contract.py`, so Vietnamese or US stocks can be added with another loader.

The source is [Binance's public data](https://github.com/binance/binance-public-data).
This project is for research: it places no trades.
