from collections import defaultdict

import pandas as pd


def match_trades_fifo(df: pd.DataFrame) -> pd.DataFrame:
    """
    Matches BUY and SELL rows into completed trades using FIFO.

    Current scope:
    - long-only trades
    - stocks/ETFs
    - partial sells supported
    - short selling ignored for now
    """
    buy_queues = defaultdict(list)
    completed = []

    for _, row in df.iterrows():
        ticker = row["ticker"]
        action = row["action"]
        quantity = float(row["quantity"])
        price = float(row["price"])
        date = row["date"]
        thesis = row.get("thesis", "unknown")
        fee = float(row.get("fee", 0) or 0)

        if action == "BUY":
            buy_queues[ticker].append(
                {
                    "date": date,
                    "quantity": quantity,
                    "price": price,
                    "thesis": thesis,
                    "fee": fee,
                }
            )

        elif action == "SELL":
            remaining = quantity

            while remaining > 0 and buy_queues[ticker]:
                buy = buy_queues[ticker][0]
                matched_qty = min(remaining, buy["quantity"])

                completed.append(
                    {
                        "ticker": ticker,
                        "buy_date": buy["date"],
                        "sell_date": date,
                        "quantity": matched_qty,
                        "buy_price": buy["price"],
                        "sell_price": price,
                        "thesis": buy["thesis"],
                    }
                )

                buy["quantity"] -= matched_qty
                remaining -= matched_qty

                if buy["quantity"] <= 0:
                    buy_queues[ticker].pop(0)

    completed_df = pd.DataFrame(completed)

    if not completed_df.empty:
        completed_df["return_pct"] = (
            (completed_df["sell_price"] - completed_df["buy_price"])
            / completed_df["buy_price"]
        ) * 100

        completed_df["holding_days"] = (
            pd.to_datetime(completed_df["sell_date"])
            - pd.to_datetime(completed_df["buy_date"])
        ).dt.days

        completed_df["buy_value"] = completed_df["buy_price"] * completed_df["quantity"]
        completed_df["sell_value"] = completed_df["sell_price"] * completed_df["quantity"]
        completed_df["pnl"] = completed_df["sell_value"] - completed_df["buy_value"]

    return completed_df