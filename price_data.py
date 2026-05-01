import pandas as pd
import yfinance as yf


def get_price_history(ticker: str, start_date, end_date) -> pd.DataFrame:
    ticker = str(ticker).upper().strip()

    start = pd.to_datetime(start_date) - pd.Timedelta(days=30)
    end = pd.to_datetime(end_date) + pd.Timedelta(days=30)

    df = yf.download(
        ticker,
        start=start.strftime("%Y-%m-%d"),
        end=end.strftime("%Y-%m-%d"),
        interval="1d",
        auto_adjust=False,
        progress=False,
    )

    if df.empty:
        raise ValueError(f"No price data found for {ticker}")

    df = df.reset_index()

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]

    df.columns = [str(c).lower().replace(" ", "_") for c in df.columns]

    if "date" not in df.columns:
        raise ValueError(f"Price data for {ticker} does not contain a date column")

    if "close" not in df.columns:
        raise ValueError(f"Price data for {ticker} does not contain a close column")

    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None)
    df["close"] = pd.to_numeric(df["close"], errors="coerce")

    df = df.dropna(subset=["date", "close"]).copy()
    df = df.sort_values("date").reset_index(drop=True)

    return df