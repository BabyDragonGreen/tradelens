import re

import pandas as pd


COLUMN_ALIASES = {
    "date": [
        "date",
        "trade date",
        "transaction date",
        "execution date",
        "filled date",
        "fill date",
        "time",
        "datetime",
        "order time",
        "activity date",
        "create date",
        "createdate",
    ],
    "ticker": [
        "ticker",
        "symbol",
        "security",
        "instrument",
        "asset",
        "underlying",
        "stock",
        "product",
        "security symbol",
    ],
    "action": [
        "action",
        "side",
        "transaction type",
        "transactiontype",
        "type",
        "buy/sell",
        "operation",
        "order side",
        "trade type",
    ],
    "quantity": [
        "quantity",
        "qty",
        "shares",
        "share quantity",
        "units",
        "filled quantity",
        "filled qty",
        "amount",
    ],
    "price": [
        "price",
        "fill price",
        "filled price",
        "execution price",
        "avg price",
        "average price",
        "trade price",
        "limit price",
        "cost per share",
    ],
    "fee": [
        "fee",
        "fees",
        "commission",
        "commissions",
        "transaction fee",
    ],
    "thesis": [
        "thesis",
        "strategy",
        "trade thesis",
        "reason",
        "rationale",
        "setup",
        "trade setup",
        "trade idea",
        "companyname",
        "company name",
    ],
}


ACTION_ALIASES = {
    "BUY": {
        "buy",
        "b",
        "bot",
        "bought",
        "buy to open",
        "buy to close",
        "long",
        "purchase",
        "market - buy",
        "market buy",
    },
    "SELL": {
        "sell",
        "s",
        "sld",
        "sold",
        "sell to open",
        "sell to close",
        "close",
        "sale",
        "market - sell",
        "market sell",
    },
}


def _clean_header(value: str) -> str:
    value = str(value).strip().lower()
    return re.sub(r"[^a-z0-9]+", "", value)


def _clean_money_series(series: pd.Series) -> pd.Series:
    return (
        series.astype(str)
        .str.replace("$", "", regex=False)
        .str.replace(",", "", regex=False)
        .str.replace("(", "-", regex=False)
        .str.replace(")", "", regex=False)
        .str.strip()
    )


def _normalize_action_value(value) -> str:
    raw = str(value).strip().lower()

    for canonical, aliases in ACTION_ALIASES.items():
        if raw in aliases:
            return canonical

    if "buy" in raw or "bought" in raw:
        return "BUY"

    if "sell" in raw or "sold" in raw:
        return "SELL"

    return str(value).strip().upper()


def _parse_stocktrak_date_series(series: pd.Series) -> pd.Series:
    # StockTrak often uses dates like: 03/27/2026 - 09:32
    cleaned = series.astype(str).str.strip().str.replace(" - ", " ", regex=False)
    return pd.to_datetime(cleaned, errors="coerce")


def _looks_like_stocktrak(df: pd.DataFrame) -> bool:
    cleaned_columns = {_clean_header(col) for col in df.columns}

    required_stocktrak_columns = {
        "symbol",
        "transactiontype",
        "quantity",
        "price",
        "createdate",
    }

    return required_stocktrak_columns.issubset(cleaned_columns)


def _filter_stocktrak_rows(df: pd.DataFrame):
    """
    Keeps only StockTrak equity buy/sell transactions.

    StockTrak files may include dividends, interest, cash movement, or other
    rows that are not buy/sell stock trades. The current TradeLens engine only
    analyzes completed BUY -> SELL decisions, so these rows are skipped.
    """
    filtered = df.copy()
    original_rows = len(filtered)

    cleaned_to_original = {_clean_header(col): col for col in filtered.columns}

    transaction_col = cleaned_to_original.get("transactiontype")
    security_type_col = cleaned_to_original.get("securitytype")

    skipped_non_buy_sell_rows = 0
    skipped_non_equity_rows = 0

    if transaction_col is not None:
        before = len(filtered)
        transaction_text = filtered[transaction_col].astype(str).str.lower().str.strip()
        filtered = filtered[
            transaction_text.isin(["market - buy", "market - sell", "market buy", "market sell"])
        ].copy()
        skipped_non_buy_sell_rows = before - len(filtered)

    if security_type_col is not None:
        before = len(filtered)
        security_text = filtered[security_type_col].astype(str).str.lower().str.strip()
        filtered = filtered[security_text.isin(["equities", "equity", "stock", "stocks"])].copy()
        skipped_non_equity_rows = before - len(filtered)

    stocktrak_report = {
        "detected_format": "StockTrak transaction history",
        "original_rows": original_rows,
        "skipped_non_buy_sell_rows": skipped_non_buy_sell_rows,
        "skipped_non_equity_rows": skipped_non_equity_rows,
        "rows_used_after_stocktrak_filter": len(filtered),
    }

    return filtered, stocktrak_report


def standardize_trade_columns(df: pd.DataFrame):
    """
    Converts common broker/export column names into TradeLens internal names.

    Returns:
        standardized_df, mapping_report
    """
    standardized = df.copy()

    mapping_report = {}

    if _looks_like_stocktrak(standardized):
        standardized, stocktrak_report = _filter_stocktrak_rows(standardized)
        mapping_report.update(stocktrak_report)
    else:
        mapping_report["detected_format"] = "Generic trade file"

    alias_lookup = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            alias_lookup[_clean_header(alias)] = canonical

    rename_map = {}

    for col in standardized.columns:
        cleaned = _clean_header(col)
        if cleaned in alias_lookup:
            canonical = alias_lookup[cleaned]

            if canonical not in rename_map.values():
                rename_map[col] = canonical
                mapping_report[str(col)] = canonical

    standardized = standardized.rename(columns=rename_map)

    # StockTrak-specific date cleanup after CreateDate -> date.
    if mapping_report.get("detected_format") == "StockTrak transaction history" and "date" in standardized.columns:
        standardized["date"] = _parse_stocktrak_date_series(standardized["date"])

    # If action is missing but quantity is signed, infer BUY/SELL from quantity.
    if "action" not in standardized.columns and "quantity" in standardized.columns:
        qty_numeric = pd.to_numeric(_clean_money_series(standardized["quantity"]), errors="coerce")
        standardized["action"] = qty_numeric.apply(lambda x: "SELL" if x < 0 else "BUY")
        standardized["quantity"] = qty_numeric.abs()

    if "action" in standardized.columns:
        standardized["action"] = standardized["action"].apply(_normalize_action_value)

    if "quantity" in standardized.columns:
        standardized["quantity"] = pd.to_numeric(
            _clean_money_series(standardized["quantity"]),
            errors="coerce",
        ).abs()

    if "price" in standardized.columns:
        standardized["price"] = pd.to_numeric(
            _clean_money_series(standardized["price"]),
            errors="coerce",
        )

    if "fee" in standardized.columns:
        standardized["fee"] = pd.to_numeric(
            _clean_money_series(standardized["fee"]),
            errors="coerce",
        ).fillna(0)

    if "thesis" not in standardized.columns:
        standardized["thesis"] = "unknown"

    return standardized, mapping_report