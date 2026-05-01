import pandas as pd


LONG_TERM_THESES = {
    "value",
    "growth",
    "long-term growth",
    "long term growth",
    "long-term",
    "long term",
    "fundamental",
    "investment",
}


SHORT_TERM_THESES = {
    "momentum",
    "swing",
    "technical",
    "day trade",
    "short-term",
    "short term",
    "speculation",
    "event",
    "news",
}


def safe_float(row, column):
    if column not in row:
        return None

    value = row[column]

    if pd.isna(value):
        return None

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def safe_int(row, column):
    value = safe_float(row, column)
    if value is None:
        return None
    return int(round(value))


def clean_thesis(value):
    if value is None or pd.isna(value):
        return "unknown"
    return str(value).strip().lower()


def generate_trade_review(row):
    """
    Converts one analyzed trade row into an educational review.

    This intentionally avoids saying the user was objectively right or wrong.
    It focuses on outcome, benchmark context, risk control, thesis consistency,
    and reflection.
    """
    if "analysis_error" in row and pd.notna(row["analysis_error"]):
        return {
            "category": "Data issue",
            "card_class": "neutral",
            "symbol": "◇",
            "headline": "This trade could not be fully analyzed.",
            "insight": (
                "TradeLens could not fetch or align enough market data for this trade. "
                "Check whether the ticker, dates, and price source are valid."
            ),
            "questions": [
                "Is the ticker symbol correct?",
                "Were the trade dates valid market dates?",
                "Is this security supported by the current data source?",
            ],
            "tags": ["Data quality"],
        }

    actual_return = safe_float(row, "return_pct")
    benchmark_return = safe_float(row, "benchmark_return_pct")
    excess_return = safe_float(row, "excess_return_pct")
    missed_5d = safe_float(row, "missed_upside_5d_pct")
    missed_10d = safe_float(row, "missed_upside_10d_pct")
    missed_20d = safe_float(row, "missed_upside_20d_pct")
    avoided_downside_20d = safe_float(row, "avoided_downside_20d_pct")
    holding_days = safe_int(row, "holding_days")
    entry_runup_5d = safe_float(row, "entry_runup_5d_pct")
    max_drawdown = safe_float(row, "max_drawdown_during_trade_pct")
    thesis = clean_thesis(row.get("thesis", "unknown"))

    if actual_return is None:
        return {
            "category": "Needs review",
            "card_class": "neutral",
            "symbol": "?",
            "headline": "This trade does not have enough return information yet.",
            "insight": (
                "TradeLens found the trade, but the return data is incomplete. "
                "Review the uploaded execution prices and quantity fields."
            ),
            "questions": [
                "Are both buy and sell prices included?",
                "Was the trade only partially closed?",
                "Is the uploaded file missing execution information?",
            ],
            "tags": ["Incomplete trade"],
        }

    tags = []
    questions = [
        "What was your original reason for entering this trade?",
        "Did that reason actually change before exiting?",
        "Did the exit follow a planned rule or a short-term reaction?",
    ]

    thesis_mismatch = (
        holding_days is not None
        and holding_days <= 5
        and thesis in LONG_TERM_THESES
    )

    strong_missed_upside = missed_20d is not None and missed_20d >= 8
    mild_missed_upside = missed_20d is not None and 4 <= missed_20d < 8
    limited_missed_upside = missed_20d is not None and missed_20d < 3

    outperformed = excess_return is not None and excess_return > 0
    underperformed = excess_return is not None and excess_return < 0

    strong_entry_runup = entry_runup_5d is not None and entry_runup_5d >= 8
    meaningful_drawdown = max_drawdown is not None and max_drawdown <= -8
    avoided_meaningful_downside = avoided_downside_20d is not None and avoided_downside_20d >= 5

    # Priority 1: unusually strong realized outcome.
    if (
        actual_return >= 8
        and (excess_return is None or excess_return >= 3)
        and not strong_missed_upside
    ):
        category = "Exceptional outcome"
        card_class = "exceptional"
        symbol = "✦✦"
        headline = "This trade had a strong realized outcome and favorable benchmark context."
        insight = (
            "The trade generated a strong positive return and appears to have performed well "
            "relative to the benchmark. This is a good candidate to study: identify what part "
            "of the setup was repeatable, and what part may have been market luck."
        )
        tags = ["Strong outcome", "Benchmark strength"]

    # Priority 2: profitable and benchmark-aware.
    elif actual_return > 0 and (excess_return is None or excess_return >= 0) and not strong_missed_upside:
        category = "Strong execution"
        card_class = "good"
        symbol = "✓"
        headline = "This trade was profitable and held up well against the benchmark."
        insight = (
            "The trade made money based on your execution prices and did not show a major "
            "benchmark-relative weakness. Review what made the entry and exit disciplined, "
            "so the process can be repeated."
        )
        tags = ["Profitable", "Benchmark-aware"]

    # Priority 3: profitable but with possible process issues.
    elif actual_return > 0:
        category = "Profitable but mixed"
        card_class = "mixed"
        symbol = "△"
        headline = "This trade made money, but the review is not purely positive."
        insight = (
            "The position ended profitably, but there may still be something to review. "
            "A profitable trade can still be process-weak if it lagged the benchmark, "
            "used unclear risk rules, or exited before much of the move developed."
        )
        tags = ["Profitable", "Review process"]

    # Priority 4: loss followed by strong rebound.
    elif actual_return < 0 and strong_missed_upside:
        category = "Early-exit candidate"
        card_class = "early_exit"
        symbol = "↺"
        headline = "The trade was closed at a loss, but the stock later recovered meaningfully."
        insight = (
            "After the sale, the stock showed meaningful upside within the next 20 trading days. "
            "This does not automatically mean the sale was wrong, because risk control can still "
            "be rational. But it is worth reviewing whether the exit came from a clear rule, "
            "a changed thesis, or short-term fear."
        )
        tags = ["Possible fear exit", "Thesis review"]

    # Priority 5: loss, but relatively defensive.
    elif actual_return < 0 and outperformed:
        category = "Risk-control exit"
        card_class = "defensive"
        symbol = "◇"
        headline = "This trade lost money, but it performed better than the benchmark context."
        insight = (
            "The trade had a negative realized return, but it held up better than the benchmark "
            "over the same period. This may indicate a defensive exit or controlled loss rather "
            "than a clearly poor decision."
        )
        tags = ["Controlled loss", "Relative strength"]

    # Priority 6: loss and weak relative performance.
    elif actual_return < 0 and underperformed:
        category = "Weak outcome"
        card_class = "bad"
        symbol = "!"
        headline = "This trade lost money and underperformed the benchmark."
        insight = (
            "The trade had both a negative realized return and weak benchmark-relative performance. "
            "This should be reviewed carefully, especially around entry timing, thesis clarity, "
            "position size, and whether there was a defined exit rule."
        )
        tags = ["Weak outcome", "Benchmark underperformance"]

    else:
        category = "Review candidate"
        card_class = "neutral"
        symbol = "·"
        headline = "This trade deserves a neutral review."
        insight = (
            "The trade does not fall into a strong category yet. Review the thesis, timing, "
            "risk, and benchmark context before drawing a conclusion."
        )
        tags = ["General review"]

    # Secondary flags.
    if benchmark_return is not None:
        tags.append("Benchmark context")

    if underperformed:
        tags.append("Benchmark underperformance")

    if mild_missed_upside or strong_missed_upside:
        tags.append("Post-exit upside")

    if limited_missed_upside and actual_return < 0:
        tags.append("Limited missed upside")

    if thesis_mismatch:
        tags.append("Thesis mismatch")
        insight += (
            " Also, this was labeled as a longer-term thesis but held for only a few days. "
            "That may indicate a mismatch between the stated strategy and the actual behavior."
        )
        questions.append("Was this really a long-term thesis, or was it actually a short-term trade?")

    if holding_days is not None and holding_days <= 2:
        tags.append("Very short hold")
        questions.append("Was the very short holding period planned before entry?")

    if strong_entry_runup:
        tags.append("Momentum-chasing check")
        insight += (
            " The stock had already risen noticeably before entry, so it may be useful to check "
            "whether the trade was based on a clear setup or recent price excitement."
        )
        questions.append("Did you enter because of a planned setup, or because the stock had recently moved up?")

    if meaningful_drawdown:
        tags.append("Drawdown pressure")
        questions.append("How did you decide whether to keep holding during the drawdown?")

    if avoided_meaningful_downside:
        tags.append("Avoided downside")
        insight += (
            " The post-sale path also suggests the exit may have avoided additional downside, "
            "which is important context before judging the trade too harshly."
        )

    return {
        "category": category,
        "card_class": card_class,
        "symbol": symbol,
        "headline": headline,
        "insight": insight,
        "questions": questions,
        "tags": list(dict.fromkeys(tags)),
    }


def add_review_columns(df: pd.DataFrame) -> pd.DataFrame:
    reviewed = df.copy()

    categories = []
    classes = []
    symbols = []
    headlines = []

    for _, row in reviewed.iterrows():
        review = generate_trade_review(row)
        categories.append(review["category"])
        classes.append(review["card_class"])
        symbols.append(review["symbol"])
        headlines.append(review["headline"])

    reviewed["review_category"] = categories
    reviewed["review_class"] = classes
    reviewed["review_symbol"] = symbols
    reviewed["review_headline"] = headlines

    return reviewed