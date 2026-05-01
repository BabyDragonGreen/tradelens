import pandas as pd

from price_data import get_price_history


def _safe_float(value):
    if pd.isna(value):
        return None

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _first_close_on_or_after(price_df: pd.DataFrame, target_date):
    target_date = pd.to_datetime(target_date)

    rows = price_df.loc[price_df["date"] >= target_date, "close"]

    if rows.empty:
        return None

    return float(rows.iloc[0])


def _last_close_on_or_before(price_df: pd.DataFrame, target_date):
    target_date = pd.to_datetime(target_date)

    rows = price_df.loc[price_df["date"] <= target_date, "close"]

    if rows.empty:
        return None

    return float(rows.iloc[-1])


def _future_closes_after(price_df: pd.DataFrame, sell_date, days: int) -> pd.Series:
    sell_date = pd.to_datetime(sell_date)
    return price_df.loc[price_df["date"] > sell_date, "close"].head(days)


def _past_closes_before(price_df: pd.DataFrame, buy_date, days: int) -> pd.Series:
    buy_date = pd.to_datetime(buy_date)
    return price_df.loc[price_df["date"] < buy_date, "close"].tail(days)


def analyze_trade_row(row, benchmark="SPY"):
    ticker = row["ticker"]
    buy_date = pd.to_datetime(row["buy_date"])
    sell_date = pd.to_datetime(row["sell_date"])

    buy_price = _safe_float(row.get("buy_price"))
    sell_price = _safe_float(row.get("sell_price"))
    execution_return = _safe_float(row.get("return_pct"))

    if buy_price is None or sell_price is None:
        raise ValueError("Missing execution buy/sell price")

    if execution_return is None:
        execution_return = (sell_price - buy_price) / buy_price * 100

    # Add enough future buffer for 20 trading days after sell.
    stock_prices = get_price_history(ticker, buy_date, sell_date + pd.Timedelta(days=70))
    bench_prices = get_price_history(benchmark, buy_date, sell_date + pd.Timedelta(days=70))

    stock_prices["date"] = pd.to_datetime(stock_prices["date"])
    bench_prices["date"] = pd.to_datetime(bench_prices["date"])

    stock_buy_close = _first_close_on_or_after(stock_prices, buy_date)
    stock_sell_close = _first_close_on_or_after(stock_prices, sell_date)
    bench_buy = _first_close_on_or_after(bench_prices, buy_date)
    bench_sell = _first_close_on_or_after(bench_prices, sell_date)

    if bench_buy is None or bench_sell is None:
        raise ValueError(f"Not enough benchmark price data for {benchmark}")

    benchmark_return = (bench_sell - bench_buy) / bench_buy * 100
    excess_return = execution_return - benchmark_return

    market_close_return = None
    if stock_buy_close is not None and stock_sell_close is not None:
        market_close_return = (stock_sell_close - stock_buy_close) / stock_buy_close * 100

    missed_upside_5d = None
    missed_upside_10d = None
    missed_upside_20d = None
    avoided_downside_20d = None
    post_exit_return_20d = None

    future_5 = _future_closes_after(stock_prices, sell_date, 5)
    future_10 = _future_closes_after(stock_prices, sell_date, 10)
    future_20 = _future_closes_after(stock_prices, sell_date, 20)

    if len(future_5) >= 1:
        max_5 = future_5.max()
        missed_upside_5d = (max_5 - sell_price) / sell_price * 100

    if len(future_10) >= 1:
        max_10 = future_10.max()
        missed_upside_10d = (max_10 - sell_price) / sell_price * 100

    if len(future_20) >= 1:
        max_20 = future_20.max()
        min_20 = future_20.min()
        last_20 = future_20.iloc[-1]

        missed_upside_20d = (max_20 - sell_price) / sell_price * 100
        avoided_downside_20d = max(0, (sell_price - min_20) / sell_price * 100)
        post_exit_return_20d = (last_20 - sell_price) / sell_price * 100

    entry_runup_5d = None
    past_5 = _past_closes_before(stock_prices, buy_date, 5)
    buy_close = _first_close_on_or_after(stock_prices, buy_date)

    if len(past_5) >= 1 and buy_close is not None:
        entry_runup_5d = (buy_close - past_5.iloc[0]) / past_5.iloc[0] * 100

    max_drawdown_during_trade = None
    hold_period = stock_prices.loc[
        (stock_prices["date"] >= buy_date) & (stock_prices["date"] <= sell_date),
        "close",
    ]

    if len(hold_period) >= 1:
        min_during_hold = hold_period.min()
        max_drawdown_during_trade = (min_during_hold - buy_price) / buy_price * 100

    return {
        "market_close_return_pct": market_close_return,
        "benchmark_return_pct": benchmark_return,
        "excess_return_pct": excess_return,
        "missed_upside_5d_pct": missed_upside_5d,
        "missed_upside_10d_pct": missed_upside_10d,
        "missed_upside_20d_pct": missed_upside_20d,
        "avoided_downside_20d_pct": avoided_downside_20d,
        "post_exit_return_20d_pct": post_exit_return_20d,
        "entry_runup_5d_pct": entry_runup_5d,
        "max_drawdown_during_trade_pct": max_drawdown_during_trade,
    }


def analyze_completed_trades(completed_df: pd.DataFrame) -> pd.DataFrame:
    rows = []

    for _, row in completed_df.iterrows():
        try:
            result = analyze_trade_row(row)
            merged = row.to_dict()
            merged.update(result)
            rows.append(merged)
        except Exception as e:
            merged = row.to_dict()
            merged["analysis_error"] = str(e)
            rows.append(merged)

    return pd.DataFrame(rows)