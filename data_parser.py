import pandas as pd


REQUIRED_COLUMNS = ["date", "ticker", "action", "quantity", "price"]


def load_trade_file(uploaded_file) -> pd.DataFrame:
    name = uploaded_file.name.lower()

    if name.endswith(".csv"):
        return pd.read_csv(uploaded_file)

    if name.endswith(".xlsx"):
        return pd.read_excel(uploaded_file)

    raise ValueError("Unsupported file type. Please upload a CSV or Excel file.")


def _normalize_action(value: str) -> str:
    raw = str(value).strip().upper()

    if "BUY" in raw or raw in {"B", "BOT", "BOUGHT", "PURCHASE"}:
        return "BUY"

    if "SELL" in raw or raw in {"S", "SLD", "SOLD", "SALE"}:
        return "SELL"

    return raw


def normalize_trade_data(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns after mapping: {missing}")

    df = df.dropna(subset=["date", "ticker", "action", "quantity", "price"]).copy()

    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["ticker"] = df["ticker"].astype(str).str.upper().str.strip()
    df["action"] = df["action"].apply(_normalize_action)
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce").abs()
    df["price"] = pd.to_numeric(df["price"], errors="coerce")

    if "fee" in df.columns:
        df["fee"] = pd.to_numeric(df["fee"], errors="coerce").fillna(0)
    else:
        df["fee"] = 0.0

    if "thesis" not in df.columns:
        df["thesis"] = "unknown"

    df["thesis"] = df["thesis"].fillna("unknown").astype(str).str.strip().replace("", "unknown")

    df = df.dropna(subset=["date", "quantity", "price"]).copy()
    df = df[df["action"].isin(["BUY", "SELL"])].copy()

    if df.empty:
        raise ValueError("No valid BUY or SELL rows found after cleaning.")

    df = df.sort_values("date").reset_index(drop=True)
    return df