import math
from collections import defaultdict

import pandas as pd

from price_data import get_price_history


def _safe_float(value):
    if value is None or pd.isna(value):
        return None

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _pct_change(new_value, old_value):
    new_value = _safe_float(new_value)
    old_value = _safe_float(old_value)

    if new_value is None or old_value is None or old_value == 0:
        return None

    return (new_value - old_value) / old_value * 100


def _market_ticker(ticker):
    # yfinance usually uses BRK-B instead of BRK.B.
    return str(ticker).upper().strip().replace(".", "-")


def get_open_positions_fifo(clean_df: pd.DataFrame) -> pd.DataFrame:
    """
    Finds remaining open positions using FIFO lot matching.

    Completed BUY -> SELL shares are removed.
    Unmatched BUY quantities become open positions.
    """
    lots_by_ticker = defaultdict(list)

    df = clean_df.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.sort_values("date").reset_index(drop=True)

    for _, row in df.iterrows():
        ticker = str(row["ticker"]).upper().strip()
        action = str(row["action"]).upper().strip()
        quantity = float(row["quantity"])
        price = float(row["price"])
        date = row["date"]
        thesis = row.get("thesis", "unknown")

        if action == "BUY":
            lots_by_ticker[ticker].append(
                {
                    "buy_date": date,
                    "remaining_quantity": quantity,
                    "buy_price": price,
                    "thesis": thesis,
                }
            )

        elif action == "SELL":
            remaining_to_sell = abs(quantity)

            while remaining_to_sell > 0 and lots_by_ticker[ticker]:
                lot = lots_by_ticker[ticker][0]
                matched_quantity = min(remaining_to_sell, lot["remaining_quantity"])

                lot["remaining_quantity"] -= matched_quantity
                remaining_to_sell -= matched_quantity

                if lot["remaining_quantity"] <= 0:
                    lots_by_ticker[ticker].pop(0)

    open_rows = []

    for ticker, lots in lots_by_ticker.items():
        active_lots = [lot for lot in lots if lot["remaining_quantity"] > 0]

        if not active_lots:
            continue

        total_quantity = sum(lot["remaining_quantity"] for lot in active_lots)
        cost_basis = sum(lot["remaining_quantity"] * lot["buy_price"] for lot in active_lots)
        average_cost = cost_basis / total_quantity if total_quantity else None

        first_buy_date = min(lot["buy_date"] for lot in active_lots)
        latest_buy_date = max(lot["buy_date"] for lot in active_lots)

        theses = sorted(
            {
                str(lot.get("thesis", "unknown")).strip()
                for lot in active_lots
                if str(lot.get("thesis", "unknown")).strip()
            }
        )

        open_rows.append(
            {
                "ticker": ticker,
                "remaining_quantity": total_quantity,
                "average_cost": average_cost,
                "cost_basis": cost_basis,
                "first_buy_date": first_buy_date,
                "latest_buy_date": latest_buy_date,
                "open_lots": len(active_lots),
                "thesis": " / ".join(theses) if theses else "unknown",
            }
        )

    return pd.DataFrame(open_rows)


def _compute_recent_return(close_series: pd.Series, periods: int):
    if len(close_series) <= periods:
        return None

    latest_close = close_series.iloc[-1]
    earlier_close = close_series.iloc[-periods - 1]

    return _pct_change(latest_close, earlier_close)


def _compute_moving_average_distance(close_series: pd.Series, latest_close: float, window: int):
    if len(close_series) < window:
        return None, None

    moving_average = close_series.tail(window).mean()
    distance_pct = _pct_change(latest_close, moving_average)

    return moving_average, distance_pct


def _compute_atr_like_pct(price_df: pd.DataFrame, window: int = 14):
    if "high" not in price_df.columns or "low" not in price_df.columns or "close" not in price_df.columns:
        return None

    recent = price_df.tail(window).copy()

    if len(recent) < 5:
        return None

    high = pd.to_numeric(recent["high"], errors="coerce")
    low = pd.to_numeric(recent["low"], errors="coerce")
    close = pd.to_numeric(recent["close"], errors="coerce")

    daily_range_pct = (high - low) / close * 100
    return daily_range_pct.mean()


def _analyze_open_position_row(row, benchmark="SPY"):
    ticker = row["ticker"]
    market_ticker = _market_ticker(ticker)

    first_buy_date = pd.to_datetime(row["first_buy_date"])
    today = pd.Timestamp.today().normalize()

    stock_prices = get_price_history(market_ticker, first_buy_date, today)
    stock_prices = stock_prices.copy()
    stock_prices["date"] = pd.to_datetime(stock_prices["date"], errors="coerce")
    stock_prices = stock_prices[stock_prices["date"] >= first_buy_date].sort_values("date")

    if stock_prices.empty or "close" not in stock_prices.columns:
        raise ValueError(f"No usable price history found for {ticker}")

    stock_prices["close"] = pd.to_numeric(stock_prices["close"], errors="coerce")
    stock_prices = stock_prices.dropna(subset=["close"])

    if stock_prices.empty:
        raise ValueError(f"No usable close prices found for {ticker}")

    latest_price_date = stock_prices["date"].iloc[-1]
    latest_close = float(stock_prices["close"].iloc[-1])

    remaining_quantity = float(row["remaining_quantity"])
    average_cost = float(row["average_cost"])
    cost_basis = float(row["cost_basis"])

    market_value = remaining_quantity * latest_close
    unrealized_pnl = market_value - cost_basis
    unrealized_return_pct = _pct_change(latest_close, average_cost)

    high_close_since_entry = float(stock_prices["close"].max())
    low_close_since_entry = float(stock_prices["close"].min())

    current_drawdown_from_high_pct = _pct_change(latest_close, high_close_since_entry)

    rolling_peak = stock_prices["close"].cummax()
    drawdown_series = (stock_prices["close"] - rolling_peak) / rolling_peak * 100
    max_drawdown_while_held_pct = float(drawdown_series.min())

    return_5d_pct = _compute_recent_return(stock_prices["close"], 5)
    return_20d_pct = _compute_recent_return(stock_prices["close"], 20)
    return_50d_pct = _compute_recent_return(stock_prices["close"], 50)

    ma20, price_vs_ma20_pct = _compute_moving_average_distance(
        stock_prices["close"], latest_close, 20
    )
    ma50, price_vs_ma50_pct = _compute_moving_average_distance(
        stock_prices["close"], latest_close, 50
    )

    daily_returns = stock_prices["close"].pct_change().dropna()
    recent_returns = daily_returns.tail(20)

    avg_daily_abs_move_20d_pct = None
    annualized_volatility_20d_pct = None

    if not recent_returns.empty:
        avg_daily_abs_move_20d_pct = recent_returns.abs().mean() * 100

    if len(recent_returns) >= 5:
        annualized_volatility_20d_pct = recent_returns.std() * math.sqrt(252) * 100

    atr_like_14d_pct = _compute_atr_like_pct(stock_prices, 14)

    profit_cushion_pct = None
    if latest_close and latest_close != 0:
        profit_cushion_pct = (latest_close - average_cost) / latest_close * 100

    benchmark_return_pct = None
    excess_vs_benchmark_pct = None

    try:
        benchmark_prices = get_price_history(benchmark, first_buy_date, latest_price_date)
        benchmark_prices = benchmark_prices.copy()
        benchmark_prices["date"] = pd.to_datetime(benchmark_prices["date"], errors="coerce")
        benchmark_prices = benchmark_prices[
            benchmark_prices["date"] >= first_buy_date
        ].sort_values("date")

        benchmark_prices["close"] = pd.to_numeric(benchmark_prices["close"], errors="coerce")
        benchmark_prices = benchmark_prices.dropna(subset=["close"])

        if not benchmark_prices.empty:
            benchmark_start_close = benchmark_prices["close"].iloc[0]
            benchmark_latest_close = benchmark_prices["close"].iloc[-1]
            benchmark_return_pct = _pct_change(benchmark_latest_close, benchmark_start_close)

            if benchmark_return_pct is not None and unrealized_return_pct is not None:
                excess_vs_benchmark_pct = unrealized_return_pct - benchmark_return_pct

    except Exception:
        benchmark_return_pct = None
        excess_vs_benchmark_pct = None

    holding_days = (latest_price_date - first_buy_date).days

    return {
        "latest_price_date": latest_price_date,
        "latest_close": latest_close,
        "market_value": market_value,
        "unrealized_pnl": unrealized_pnl,
        "unrealized_return_pct": unrealized_return_pct,
        "benchmark_return_pct": benchmark_return_pct,
        "excess_vs_benchmark_pct": excess_vs_benchmark_pct,
        "holding_days": holding_days,
        "high_close_since_entry": high_close_since_entry,
        "low_close_since_entry": low_close_since_entry,
        "current_drawdown_from_high_pct": current_drawdown_from_high_pct,
        "max_drawdown_while_held_pct": max_drawdown_while_held_pct,
        "return_5d_pct": return_5d_pct,
        "return_20d_pct": return_20d_pct,
        "return_50d_pct": return_50d_pct,
        "ma20": ma20,
        "ma50": ma50,
        "price_vs_ma20_pct": price_vs_ma20_pct,
        "price_vs_ma50_pct": price_vs_ma50_pct,
        "profit_cushion_pct": profit_cushion_pct,
        "avg_daily_abs_move_20d_pct": avg_daily_abs_move_20d_pct,
        "annualized_volatility_20d_pct": annualized_volatility_20d_pct,
        "atr_like_14d_pct": atr_like_14d_pct,
    }


def _build_open_position_review(row):
    if row.get("analysis_error"):
        return {
            "open_review_category": "Data issue",
            "open_card_class": "neutral",
            "open_symbol": "!",
            "open_headline": "TradeLens could not analyze this open position reliably.",
            "open_insight": str(row.get("analysis_error")),
            "open_tags": "data issue",
            "open_questions": "Can the ticker be found on Yahoo Finance?||Is the position still open?||Are the dates and prices formatted correctly?",
        }

    ticker = row.get("ticker", "this position")
    thesis = str(row.get("thesis", "unknown")).lower()

    unrealized_return = _safe_float(row.get("unrealized_return_pct"))
    unrealized_pnl = _safe_float(row.get("unrealized_pnl"))
    excess = _safe_float(row.get("excess_vs_benchmark_pct"))
    price_vs_ma20 = _safe_float(row.get("price_vs_ma20_pct"))
    price_vs_ma50 = _safe_float(row.get("price_vs_ma50_pct"))
    return_5d = _safe_float(row.get("return_5d_pct"))
    return_20d = _safe_float(row.get("return_20d_pct"))
    drawdown_from_high = _safe_float(row.get("current_drawdown_from_high_pct"))
    max_drawdown = _safe_float(row.get("max_drawdown_while_held_pct"))
    volatility = _safe_float(row.get("avg_daily_abs_move_20d_pct"))
    holding_days = _safe_float(row.get("holding_days"))

    tags = []
    questions = []

    if unrealized_return is None:
        category = "Needs review"
        card_class = "neutral"
        symbol = "?"
        headline = "This open position needs more context before it can be reviewed."
        insight = "TradeLens could not compute a complete unrealized return for this position."
        questions = [
            "Is the cost basis correct?",
            "Is the current ticker supported by the market data source?",
            "Is this position actually still open?",
        ]

        return {
            "open_review_category": category,
            "open_card_class": card_class,
            "open_symbol": symbol,
            "open_headline": headline,
            "open_insight": insight,
            "open_tags": ", ".join(tags),
            "open_questions": "||".join(questions),
        }

    near_breakeven = abs(unrealized_return) < 2
    above_ma20 = price_vs_ma20 is not None and price_vs_ma20 >= 0
    above_ma50 = price_vs_ma50 is not None and price_vs_ma50 >= 0
    weak_20d = return_20d is not None and return_20d < 0
    strong_20d = return_20d is not None and return_20d > 5
    deep_drawdown = drawdown_from_high is not None and drawdown_from_high <= -10
    high_volatility = volatility is not None and volatility >= 3

    if unrealized_return > 15 and above_ma20 and (price_vs_ma50 is None or above_ma50):
        category = "Profitable and extended"
        card_class = "exceptional"
        symbol = "◆"
        headline = f"{ticker} is strongly profitable and still has supportive trend context."
        insight = (
            "This position is currently a strong winner. The main review question is not whether it is green, "
            "but whether the original thesis still supports continuing to hold after a large move."
        )
        tags.extend(["large unrealized gain", "trend supportive"])
        questions.extend(
            [
                "Did I define a plan for taking profits before the position became this profitable?",
                "Am I still holding because the thesis improved, or because I do not want to miss more upside?",
                "What evidence would tell me the winner is starting to weaken?",
            ]
        )

    elif unrealized_return > 0 and (above_ma20 or above_ma50) and not deep_drawdown:
        category = "Profitable and trending"
        card_class = "good"
        symbol = "✓"
        headline = f"{ticker} is profitable and the trend context is still reasonably supportive."
        insight = (
            "This position is currently profitable. Since the trend context is not showing a major weakness signal, "
            "TradeLens frames this as a thesis-management question rather than an urgent risk signal."
        )
        tags.extend(["profitable", "trend supportive"])
        questions.extend(
            [
                "Is the original thesis still valid, or has the reason for holding changed?",
                "Do I have a rule for protecting gains if the trend weakens?",
                "Would I still open this position today using the same thesis?",
            ]
        )

    elif unrealized_return > 0:
        category = "Profitable but weakening"
        card_class = "mixed"
        symbol = "△"
        headline = f"{ticker} is profitable, but some recent context looks weaker."
        insight = (
            "The position is still above cost, but recent trend or drawdown signals suggest the profit cushion deserves review. "
            "This does not mean the position should be sold; it means the reason for continuing to hold should be clear."
        )
        tags.extend(["profitable", "weakening signal"])
        questions.extend(
            [
                "How much of the current profit am I willing to give back before reassessing?",
                "Did the recent weakness actually break the thesis, or is it normal volatility?",
                "Is my holding decision based on a plan or on hoping the stock returns to its high?",
            ]
        )

    elif near_breakeven:
        category = "Near breakeven"
        card_class = "neutral"
        symbol = "•"
        headline = f"{ticker} is close to breakeven."
        insight = (
            "The position is not showing a strong gain or loss yet. This can be a useful moment to review the thesis before "
            "the position becomes emotionally harder to judge."
        )
        tags.extend(["near breakeven"])
        questions.extend(
            [
                "What needs to happen for this trade thesis to be confirmed?",
                "What evidence would make me exit before the loss becomes larger?",
                "Am I comfortable with the position size if volatility increases?",
            ]
        )

    elif unrealized_return < 0 and return_5d is not None and return_5d > 0 and not weak_20d:
        category = "Loss but stabilizing"
        card_class = "defensive"
        symbol = "↗"
        headline = f"{ticker} is still losing money, but short-term recovery signs exist."
        insight = (
            "The position is currently below cost, but the recent short-term movement is not entirely negative. "
            "The key question is whether the recovery is supported by the original thesis or only a temporary bounce."
        )
        tags.extend(["underwater", "short-term recovery"])
        questions.extend(
            [
                "Has the original reason for buying improved, worsened, or stayed the same?",
                "Am I holding because of conviction or because I do not want to realize the loss?",
                "What would confirm that this recovery is real rather than just a bounce?",
            ]
        )

    else:
        category = "Loss and weakening"
        card_class = "bad"
        symbol = "!"
        headline = f"{ticker} is currently underwater and the surrounding context is weak."
        insight = (
            "This open position is losing money and does not currently show strong supportive context. "
            "TradeLens cannot say whether to sell, but this is a clear thesis-review candidate."
        )
        tags.extend(["underwater", "weak context"])
        questions.extend(
            [
                "What specific evidence would prove the original thesis is no longer valid?",
                "Was this loss within the risk I planned before entering?",
                "Am I holding because the setup is still good, or because realizing the loss feels uncomfortable?",
            ]
        )

    if excess is not None:
        if excess > 0:
            tags.append("beating benchmark")
        else:
            tags.append("lagging benchmark")

    if deep_drawdown:
        tags.append("below recent high")

    if high_volatility:
        tags.append("high recent volatility")
        questions.append("Is the position size appropriate for this level of daily movement?")

    if "long" in thesis and holding_days is not None and holding_days < 21:
        tags.append("short hold vs long-term thesis")
        questions.append("This was tagged as long-term; am I judging it too quickly?")

    if "momentum" in thesis and price_vs_ma20 is not None and price_vs_ma20 < 0:
        tags.append("momentum thesis under pressure")
        questions.append("If this was a momentum trade, is the momentum still present?")

    if "value" in thesis and unrealized_return < 0:
        tags.append("value thesis check")
        questions.append("Has the price fallen because of temporary sentiment, or because the business case changed?")

    return {
        "open_review_category": category,
        "open_card_class": card_class,
        "open_symbol": symbol,
        "open_headline": headline,
        "open_insight": insight,
        "open_tags": ", ".join(dict.fromkeys(tags)),
        "open_questions": "||".join(dict.fromkeys(questions)),
    }


def analyze_open_positions(clean_df: pd.DataFrame, benchmark="SPY") -> pd.DataFrame:
    open_positions = get_open_positions_fifo(clean_df)

    if open_positions.empty:
        return open_positions

    rows = []

    for _, row in open_positions.iterrows():
        merged = row.to_dict()

        try:
            metrics = _analyze_open_position_row(row, benchmark=benchmark)
            merged.update(metrics)
            merged["analysis_error"] = None
        except Exception as e:
            merged["analysis_error"] = str(e)

        review = _build_open_position_review(merged)
        merged.update(review)
        rows.append(merged)

    return pd.DataFrame(rows)