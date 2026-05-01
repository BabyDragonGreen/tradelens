import html

import pandas as pd
import streamlit as st

from analytics import analyze_completed_trades
from data_parser import load_trade_file, normalize_trade_data
from insight_engine import add_review_columns, generate_trade_review
from schema_mapper import standardize_trade_columns
from trade_matcher import match_trades_fifo
from open_positions import analyze_open_positions 


st.set_page_config(page_title="TradeLens", layout="wide")


REVIEW_GLOSSARY = {
    "Exceptional outcome": "A very strong realized result with good benchmark context and no obvious major post-exit regret signal.",
    "Strong execution": "A profitable trade with solid benchmark context and no major warning signs in the exit review.",
    "Profitable but mixed": "The trade made money, but there may still be process issues such as lagging the benchmark or leaving significant upside behind.",
    "Early-exit candidate": "The trade was exited, then the stock recovered strongly afterward. This does not prove the exit was wrong, but it is worth reviewing.",
    "Risk-control exit": "The trade lost money, but the exit may still have been reasonable because it controlled downside or held up better than the benchmark.",
    "Weak outcome": "The trade lost money and also looked weak relative to the benchmark or surrounding context.",
    "Review candidate": "A neutral category for trades that do not strongly fit one label yet.",
    "Needs review": "The trade has incomplete information or needs more context before TradeLens can classify it confidently.",
    "Data issue": "TradeLens could not analyze the trade reliably because of missing, invalid, or unsupported market data.",
}


st.markdown(
    """
    <style>
    .stApp {
        background:
            radial-gradient(circle at 12% 8%, rgba(37, 99, 235, 0.35), transparent 32%),
            radial-gradient(circle at 88% 10%, rgba(14, 165, 233, 0.24), transparent 30%),
            radial-gradient(circle at 55% 95%, rgba(59, 130, 246, 0.20), transparent 30%),
            linear-gradient(135deg, #06111f 0%, #071827 42%, #0d1b2e 100%);
        color: #f8fafc;
    }

    .stApp::before {
        content: "";
        position: fixed;
        inset: 0;
        background-image:
            linear-gradient(rgba(125, 211, 252, 0.055) 1px, transparent 1px),
            linear-gradient(90deg, rgba(125, 211, 252, 0.055) 1px, transparent 1px);
        background-size: 42px 42px;
        mask-image: linear-gradient(to bottom, rgba(0,0,0,0.72), transparent 82%);
        pointer-events: none;
        z-index: 0;
    }

    .block-container {
        position: relative;
        z-index: 1;
        padding-top: 3rem;
        padding-bottom: 4rem;
        max-width: 1380px;
    }

    .hero-panel {
        position: relative;
        overflow: hidden;
        background:
            linear-gradient(135deg, rgba(15, 23, 42, 0.82), rgba(8, 47, 73, 0.50)),
            radial-gradient(circle at 90% 30%, rgba(56, 189, 248, 0.22), transparent 25%);
        border: 1px solid rgba(125, 211, 252, 0.22);
        border-radius: 28px;
        padding: 2.2rem 2.4rem;
        box-shadow: 0 24px 80px rgba(0, 0, 0, 0.35);
        margin-bottom: 1.8rem;
    }

    .hero-panel::after {
        content: "";
        position: absolute;
        right: -80px;
        top: -80px;
        width: 260px;
        height: 260px;
        background: radial-gradient(circle, rgba(56, 189, 248, 0.25), transparent 65%);
        pointer-events: none;
    }

    .hero-kicker {
        display: inline-flex;
        align-items: center;
        gap: 0.5rem;
        font-size: 0.82rem;
        letter-spacing: 0.12em;
        text-transform: uppercase;
        color: #7dd3fc;
        font-weight: 800;
        margin-bottom: 0.75rem;
    }

    .hero-title {
        font-size: 4.6rem;
        line-height: 0.95;
        font-weight: 900;
        letter-spacing: -0.06em;
        color: #f8fafc;
        margin-bottom: 1rem;
    }

    .hero-subtitle {
        font-size: 1.25rem;
        color: #c7d2fe;
        max-width: 760px;
        line-height: 1.55;
    }

    .hero-note {
        margin-top: 1rem;
        color: #8fb6d8;
        font-size: 0.92rem;
        max-width: 820px;
        line-height: 1.45;
    }

    .download-card {
        background: rgba(15, 23, 42, 0.74);
        border: 1px solid rgba(125, 211, 252, 0.24);
        border-radius: 22px;
        padding: 1.35rem 1.45rem;
        box-shadow: 0 20px 55px rgba(0, 0, 0, 0.26);
        min-height: 160px;
        margin-bottom: 0.85rem;
    }

    .download-card-title {
        font-weight: 850;
        font-size: 1.15rem;
        color: #f8fafc;
        margin-bottom: 0.45rem;
    }

    .download-card-text {
        color: #b8c7dc;
        font-size: 0.98rem;
        line-height: 1.5;
    }

    div.stDownloadButton > button {
        border-radius: 16px;
        border: 1px solid rgba(125, 211, 252, 0.60);
        background: linear-gradient(135deg, #2563eb, #0284c7);
        color: white;
        font-weight: 800;
        padding: 0.72rem 1.15rem;
        box-shadow: 0 14px 35px rgba(37, 99, 235, 0.30);
        transition: all 0.18s ease;
    }

    div.stDownloadButton > button:hover {
        border: 1px solid rgba(224, 242, 254, 0.95);
        transform: translateY(-1px);
        box-shadow: 0 18px 45px rgba(14, 165, 233, 0.38);
    }

    div[data-testid="stFileUploader"] section {
        background: rgba(15, 23, 42, 0.78);
        border: 1px dashed rgba(125, 211, 252, 0.38);
        border-radius: 20px;
    }

    div[data-testid="stMetric"] {
        background:
            linear-gradient(135deg, rgba(15, 23, 42, 0.86), rgba(15, 30, 52, 0.76));
        border: 1px solid rgba(125, 211, 252, 0.22);
        border-radius: 22px;
        padding: 1.05rem 1.15rem;
        box-shadow: 0 16px 45px rgba(0, 0, 0, 0.22);
    }

    div[data-testid="stMetricValue"] {
        font-size: 2.15rem;
        font-weight: 850;
    }

    .section-title {
        font-size: 1.4rem;
        font-weight: 850;
        color: #f8fafc;
        margin-top: 1.5rem;
        margin-bottom: 0.4rem;
    }

    .section-note {
        color: #a9bdd4;
        font-size: 0.98rem;
        margin-bottom: 0.9rem;
    }

    @keyframes softGlow {
        0% {
            box-shadow: 0 18px 55px rgba(0, 0, 0, 0.24);
            transform: translateY(0px);
        }
        100% {
            box-shadow: 0 24px 80px rgba(56, 189, 248, 0.22);
            transform: translateY(-2px);
        }
    }

    @keyframes verdictPop {
        0% {
            transform: scale(0.94);
            opacity: 0.75;
        }
        100% {
            transform: scale(1);
            opacity: 1;
        }
    }

    @keyframes warningPulse {
        0% {
            border-left-color: #f59e0b;
        }
        100% {
            border-left-color: #fb7185;
        }
    }

    @keyframes marketPulse {
        0% {
            transform: translateY(0px);
            box-shadow: 0 0 0 rgba(56, 189, 248, 0);
        }
        100% {
            transform: translateY(-2px);
            box-shadow: 0 10px 28px rgba(56, 189, 248, 0.18);
        }
    }

    .review-card {
        background:
            linear-gradient(135deg, rgba(15, 23, 42, 0.88), rgba(8, 47, 73, 0.54));
        border: 1px solid rgba(125, 211, 252, 0.22);
        border-radius: 28px;
        padding: 1.55rem 1.7rem;
        margin-bottom: 1rem;
        box-shadow: 0 18px 55px rgba(0, 0, 0, 0.24);
        animation: softGlow 0.45s ease-out;
    }

    .review-card.exceptional {
        border-left: 7px solid #a78bfa;
        background:
            linear-gradient(135deg, rgba(30, 27, 75, 0.92), rgba(8, 47, 73, 0.58)),
            radial-gradient(circle at 85% 18%, rgba(167, 139, 250, 0.28), transparent 26%);
    }

    .review-card.good {
        border-left: 7px solid #22c55e;
    }

    .review-card.mixed {
        border-left: 7px solid #f59e0b;
    }

    .review-card.early_exit {
        border-left: 7px solid #fb7185;
        animation: warningPulse 1.3s ease-in-out infinite alternate;
    }

    .review-card.defensive {
        border-left: 7px solid #38bdf8;
    }

    .review-card.bad {
        border-left: 7px solid #ef4444;
    }

    .review-card.neutral {
        border-left: 7px solid #94a3b8;
    }

    .review-topline {
        display: flex;
        justify-content: space-between;
        gap: 1rem;
        align-items: flex-start;
        margin-bottom: 0.8rem;
    }

    .review-ticker {
        font-size: 1.85rem;
        font-weight: 950;
        color: #f8fafc;
        letter-spacing: -0.03em;
    }

    .review-dates {
        font-size: 0.95rem;
        color: #9fb3c8;
        margin-top: 0.2rem;
    }

    .verdict-pill {
        display: inline-flex;
        align-items: center;
        padding: 0.47rem 0.78rem;
        border-radius: 999px;
        background: rgba(59, 130, 246, 0.16);
        border: 1px solid rgba(125, 211, 252, 0.24);
        color: #dbeafe;
        font-size: 0.88rem;
        font-weight: 900;
        white-space: nowrap;
        animation: verdictPop 0.28s ease-out;
    }

    .verdict-symbol {
        font-weight: 950;
        margin-right: 0.35rem;
    }

    .review-headline {
        margin-top: 0.4rem;
        margin-bottom: 1rem;
        color: #e0f2fe;
        font-size: 1.11rem;
        font-weight: 850;
        line-height: 1.45;
    }

    .review-grid {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 0.78rem;
        margin-top: 0.8rem;
        margin-bottom: 0.9rem;
    }

    .mini-stat {
        background: rgba(2, 6, 23, 0.38);
        border: 1px solid rgba(148, 163, 184, 0.16);
        border-radius: 16px;
        padding: 0.78rem 0.85rem;
    }

    .mini-label {
        color: #91a5bd;
        font-size: 0.8rem;
        margin-bottom: 0.28rem;
    }

    .mini-value {
        color: #f8fafc;
        font-size: 1.13rem;
        font-weight: 900;
    }

    .insight-box {
        margin-top: 1rem;
        padding: 1rem 1.1rem;
        border-radius: 18px;
        background: rgba(15, 23, 42, 0.70);
        border: 1px solid rgba(125, 211, 252, 0.20);
    }

    .insight-title {
        color: #7dd3fc;
        font-weight: 900;
        margin-bottom: 0.45rem;
        letter-spacing: 0.02em;
    }

    .review-comment {
        color: #cbd5e1;
        line-height: 1.52;
        font-size: 0.98rem;
    }

    .tag-row {
        display: flex;
        flex-wrap: wrap;
        gap: 0.45rem;
        margin-top: 0.9rem;
    }

    .review-tag {
        display: inline-flex;
        padding: 0.32rem 0.62rem;
        border-radius: 999px;
        background: rgba(59, 130, 246, 0.15);
        border: 1px solid rgba(147, 197, 253, 0.20);
        color: #bfdbfe;
        font-size: 0.78rem;
        font-weight: 800;
    }

    .nav-status {
        text-align: center;
        padding: 0.85rem 1rem;
        border-radius: 18px;
        background: rgba(15, 23, 42, 0.76);
        border: 1px solid rgba(125, 211, 252, 0.24);
        color: #dbeafe;
        font-weight: 900;
        box-shadow: 0 16px 40px rgba(0,0,0,0.22);
    }

    .market-guide-banner {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 1rem;
        background: linear-gradient(135deg, rgba(15,23,42,0.88), rgba(8,47,73,0.56));
        border: 1px solid rgba(125, 211, 252, 0.28);
        border-radius: 22px;
        padding: 1rem 1.2rem;
        box-shadow: 0 16px 45px rgba(0,0,0,0.22);
        margin-top: 0.8rem;
        margin-bottom: 1rem;
    }

    .market-guide-title {
        color: #f8fafc;
        font-weight: 900;
        font-size: 1.05rem;
        margin-bottom: 0.25rem;
    }

    .market-guide-text {
        color: #b8c7dc;
        font-size: 0.94rem;
        line-height: 1.5;
    }

    .market-guide-badge {
        flex-shrink: 0;
        padding: 0.65rem 0.95rem;
        border-radius: 999px;
        background: linear-gradient(135deg, #2563eb, #0284c7);
        border: 1px solid rgba(125, 211, 252, 0.42);
        color: white;
        font-weight: 900;
        box-shadow: 0 12px 32px rgba(37, 99, 235, 0.25);
        white-space: nowrap;
    }

    .glossary-grid {
        display: grid;
        grid-template-columns: 1fr;
        gap: 0.7rem;
    }

    .glossary-card {
        background: rgba(15, 23, 42, 0.82);
        border: 1px solid rgba(125, 211, 252, 0.18);
        border-radius: 18px;
        padding: 0.9rem 1rem;
    }

    .glossary-name {
        color: #f8fafc;
        font-weight: 900;
        margin-bottom: 0.25rem;
    }

    .glossary-desc {
        color: #cbd5e1;
        line-height: 1.5;
        font-size: 0.93rem;
    }

    .shared-reflection-panel {
        background: linear-gradient(135deg, rgba(15,23,42,0.88), rgba(8,47,73,0.50));
        border: 1px solid rgba(125, 211, 252, 0.22);
        border-radius: 22px;
        padding: 1.2rem 1.25rem;
        box-shadow: 0 16px 45px rgba(0,0,0,0.22);
        margin-top: 1rem;
    }

    .shared-reflection-title {
        color: #f8fafc;
        font-weight: 900;
        font-size: 1.1rem;
        margin-bottom: 0.35rem;
    }

    .shared-reflection-subtitle {
        color: #a9bdd4;
        margin-bottom: 0.85rem;
        line-height: 1.5;
    }

    .shared-reflection-panel ul {
        margin: 0;
        padding-left: 1.2rem;
        color: #dbe4ee;
        line-height: 1.7;
    }

    .helper-button-row {
        margin-top: 0.5rem;
        margin-bottom: 1rem;
    }

    .dataframe {
        border-radius: 18px;
    }

    button[data-baseweb="tab"] {
        font-weight: 850;
    }

    .stTabs [data-baseweb="tab-list"] {
        gap: 0.85rem;
        position: relative;
        align-items: center;
        border-bottom: 1px solid rgba(125, 211, 252, 0.20);
        padding-bottom: 0.2rem;
    }

    .stTabs [data-baseweb="tab-list"] button[data-baseweb="tab"] {
        position: relative;
        padding: 0.65rem 0.95rem;
        border-radius: 13px 13px 0 0;
        background: rgba(15, 23, 42, 0.18);
        border: 1px solid transparent;
        transition: all 0.18s ease;
    }

    .stTabs [data-baseweb="tab-list"] button[data-baseweb="tab"] p {
        font-size: 1.02rem;
        white-space: nowrap;
    }

    .stTabs [data-baseweb="tab-list"] button[data-baseweb="tab"]:hover {
        background: rgba(59, 130, 246, 0.16);
        border: 1px solid rgba(125, 211, 252, 0.20);
    }

    .stTabs [data-baseweb="tab-list"] button[data-baseweb="tab"]:not(:last-child)::after {
        content: "";
        position: absolute;
        right: -0.48rem;
        top: 28%;
        height: 44%;
        width: 1px;
        background: rgba(148, 163, 184, 0.28);
    }

    .stTabs [data-baseweb="tab-list"] button[aria-selected="true"] {
        background: rgba(37, 99, 235, 0.16);
        border: 1px solid rgba(125, 211, 252, 0.30);
    }

    .stTabs [data-baseweb="tab-list"] button:nth-child(4) {
        margin-left: 0.25rem;
        background: linear-gradient(135deg, rgba(37, 99, 235, 0.24), rgba(14, 165, 233, 0.20));
        border: 1px solid rgba(125, 211, 252, 0.50);
        border-radius: 14px 14px 0 0;
        animation: marketPulse 1.8s ease-in-out infinite alternate;
        font-weight: 950;
    }

    .stTabs [data-baseweb="tab-list"] button:nth-child(4)::before {
        content: "★ ";
        color: #7dd3fc;
        font-size: 1rem;
        margin-right: 0.15rem;
    }

    .stTabs [data-baseweb="tab-list"] button:nth-child(5) {
        background: linear-gradient(135deg, rgba(16, 185, 129, 0.18), rgba(14, 165, 233, 0.16));
        border: 1px solid rgba(94, 234, 212, 0.38);
        border-radius: 14px 14px 0 0;
        font-weight: 950;
    }

    .stTabs [data-baseweb="tab-list"] button:nth-child(5)::before {
        content: "◆ ";
        color: #5eead4;
        font-size: 0.95rem;
        margin-right: 0.15rem;
    }

    .stTabs [data-baseweb="tab-list"] button:nth-child(5)::after {
        display: none;
    }

    @media (max-width: 900px) {
        .hero-title {
            font-size: 3.2rem;
        }

        .review-grid {
            grid-template-columns: 1fr;
        }

        .review-topline {
            flex-direction: column;
        }

        .market-guide-banner {
            flex-direction: column;
            align-items: flex-start;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def format_display_table(df: pd.DataFrame, date_columns=None, decimals=2) -> pd.DataFrame:
    display_df = df.copy()

    if date_columns is None:
        date_columns = []

    for col in date_columns:
        if col in display_df.columns:
            display_df[col] = pd.to_datetime(display_df[col], errors="coerce").dt.strftime("%Y-%m-%d")

    numeric_cols = display_df.select_dtypes(include="number").columns
    display_df[numeric_cols] = display_df[numeric_cols].round(decimals)

    return display_df


def get_float(row, column):
    if column not in row:
        return None

    value = row[column]

    if pd.isna(value):
        return None

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def format_pct(value):
    if value is None:
        return "N/A"
    return f"{value:+.2f}%"


def format_date(value):
    try:
        return pd.to_datetime(value).strftime("%Y-%m-%d")
    except Exception:
        return "N/A"
    
def format_dollar(value):
    value = get_float({"x": value}, "x")

    if value is None:
        return "N/A"

    return f"${value:,.2f}"


def format_signed_dollar(value):
    value = get_float({"x": value}, "x")

    if value is None:
        return "N/A"

    sign = "+" if value >= 0 else "-"
    return f"{sign}${abs(value):,.2f}"


def render_open_position_card(row):
    ticker = html.escape(str(row.get("ticker", "N/A")))
    thesis = html.escape(str(row.get("thesis", "unknown")))

    category = html.escape(str(row.get("open_review_category", "Needs review")))
    card_class = html.escape(str(row.get("open_card_class", "neutral")))
    symbol = html.escape(str(row.get("open_symbol", "?")))
    headline = html.escape(str(row.get("open_headline", "Open position review")))
    insight = html.escape(str(row.get("open_insight", "No insight available.")))

    first_buy_date = format_date(row.get("first_buy_date"))
    latest_price_date = format_date(row.get("latest_price_date"))

    remaining_quantity = html.escape(str(round(get_float(row, "remaining_quantity") or 0, 4)))
    open_lots = html.escape(str(row.get("open_lots", "N/A")))

    average_cost = format_dollar(row.get("average_cost"))
    latest_close = format_dollar(row.get("latest_close"))
    market_value = format_dollar(row.get("market_value"))
    cost_basis = format_dollar(row.get("cost_basis"))

    unrealized_pnl = format_signed_dollar(row.get("unrealized_pnl"))
    unrealized_return = format_pct(get_float(row, "unrealized_return_pct"))
    benchmark_return = format_pct(get_float(row, "benchmark_return_pct"))
    excess_return = format_pct(get_float(row, "excess_vs_benchmark_pct"))

    profit_cushion = format_pct(get_float(row, "profit_cushion_pct"))
    drawdown_from_high = format_pct(get_float(row, "current_drawdown_from_high_pct"))
    max_drawdown = format_pct(get_float(row, "max_drawdown_while_held_pct"))

    return_5d = format_pct(get_float(row, "return_5d_pct"))
    return_20d = format_pct(get_float(row, "return_20d_pct"))
    return_50d = format_pct(get_float(row, "return_50d_pct"))

    price_vs_ma20 = format_pct(get_float(row, "price_vs_ma20_pct"))
    price_vs_ma50 = format_pct(get_float(row, "price_vs_ma50_pct"))

    avg_daily_move = format_pct(get_float(row, "avg_daily_abs_move_20d_pct"))
    annualized_vol = format_pct(get_float(row, "annualized_volatility_20d_pct"))

    holding_days = html.escape(str(row.get("holding_days", "N/A")))

    raw_tags = str(row.get("open_tags", ""))
    tags = [tag.strip() for tag in raw_tags.split(",") if tag.strip()]
    tags_html = "".join(
        f'<span class="review-tag">{html.escape(tag)}</span>'
        for tag in tags
    )

    card_html = (
        f'<div class="review-card {card_class}">'
        f'<div class="review-topline">'
        f'<div>'
        f'<div class="review-ticker">{ticker}</div>'
        f'<div class="review-dates">Open since {first_buy_date} · Latest close: {latest_price_date} · Thesis: {thesis}</div>'
        f'</div>'
        f'<div class="verdict-pill"><span class="verdict-symbol">{symbol}</span> {category}</div>'
        f'</div>'

        f'<div class="review-headline">{headline}</div>'

        f'<div class="review-grid">'
        f'<div class="mini-stat"><div class="mini-label">Unrealized P/L</div><div class="mini-value">{unrealized_pnl}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Unrealized return</div><div class="mini-value">{unrealized_return}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Excess vs benchmark</div><div class="mini-value">{excess_return}</div></div>'
        f'</div>'

        f'<div class="review-grid">'
        f'<div class="mini-stat"><div class="mini-label">Average cost</div><div class="mini-value">{average_cost}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Latest close</div><div class="mini-value">{latest_close}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Profit cushion</div><div class="mini-value">{profit_cushion}</div></div>'
        f'</div>'

        f'<div class="review-grid">'
        f'<div class="mini-stat"><div class="mini-label">Market value</div><div class="mini-value">{market_value}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Cost basis</div><div class="mini-value">{cost_basis}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Benchmark return</div><div class="mini-value">{benchmark_return}</div></div>'
        f'</div>'

        f'<div class="review-grid">'
        f'<div class="mini-stat"><div class="mini-label">5D return</div><div class="mini-value">{return_5d}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">20D return</div><div class="mini-value">{return_20d}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">50D return</div><div class="mini-value">{return_50d}</div></div>'
        f'</div>'

        f'<div class="review-grid">'
        f'<div class="mini-stat"><div class="mini-label">Distance from 20D MA</div><div class="mini-value">{price_vs_ma20}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Distance from 50D MA</div><div class="mini-value">{price_vs_ma50}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Drawdown from high</div><div class="mini-value">{drawdown_from_high}</div></div>'
        f'</div>'

        f'<div class="review-grid">'
        f'<div class="mini-stat"><div class="mini-label">Max drawdown while held</div><div class="mini-value">{max_drawdown}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Avg daily move, 20D</div><div class="mini-value">{avg_daily_move}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Annualized volatility, 20D</div><div class="mini-value">{annualized_vol}</div></div>'
        f'</div>'

        f'<div class="review-grid">'
        f'<div class="mini-stat"><div class="mini-label">Remaining shares</div><div class="mini-value">{remaining_quantity}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Open lots</div><div class="mini-value">{open_lots}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Holding period</div><div class="mini-value">{holding_days} days</div></div>'
        f'</div>'

        f'<div class="insight-box">'
        f'<div class="insight-title">Open position insight</div>'
        f'<div class="review-comment">{insight}</div>'
        f'</div>'

        f'<div class="tag-row">{tags_html}</div>'
        f'</div>'
    )

    st.markdown(card_html, unsafe_allow_html=True)


def render_open_position_questions(row):
    raw_questions = str(row.get("open_questions", ""))
    questions = [q.strip() for q in raw_questions.split("||") if q.strip()]

    if not questions:
        questions = [
            "Is the original thesis still valid?",
            "What evidence would make this position worth reducing or exiting?",
            "Is the position size appropriate for the current risk level?",
        ]

    question_items = "".join(
        f"<li>{html.escape(question)}</li>"
        for question in questions
    )

    st.markdown(
        f"""
        <div class="shared-reflection-panel">
            <div class="shared-reflection-title">Position-specific reflection questions</div>
            <div class="shared-reflection-subtitle">
                These questions are based on the current open-position status. They are not buy/sell recommendations.
            </div>
            <ul>
                {question_items}
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_market_analysis_guide():
    st.markdown(
        """
        <div class="market-guide-banner">
            <div>
                <div class="market-guide-title">New here? Start with Market analysis</div>
                <div class="market-guide-text">
                    The first three tabs help inspect the uploaded data. The main TradeLens experience is in
                    <b>Market analysis</b>, where completed trades are reviewed with benchmark context and plain-English insights.
                </div>
            </div>
            <div class="market-guide-badge">→ Click the starred Market analysis tab</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_review_glossary():
    cards = []

    for name, desc in REVIEW_GLOSSARY.items():
        cards.append(
            f'<div class="glossary-card">'
            f'<div class="glossary-name">{html.escape(name)}</div>'
            f'<div class="glossary-desc">{html.escape(desc)}</div>'
            f'</div>'
        )

    st.markdown(
        f'<div class="glossary-grid">{"".join(cards)}</div>',
        unsafe_allow_html=True,
    )


def render_shared_reflection_panel():
    st.markdown(
        """
        <div class="shared-reflection-panel">
            <div class="shared-reflection-title">General reflection checklist</div>
            <div class="shared-reflection-subtitle">
                These questions apply to almost every trade, so TradeLens shows them once instead of repeating them on every review card.
            </div>
            <ul>
                <li>What was my original thesis and intended time horizon?</li>
                <li>What specific evidence changed before I exited?</li>
                <li>Did the exit follow a rule, or was it mainly a short-term emotional reaction?</li>
                <li>Was the position size appropriate for my confidence and risk tolerance?</li>
                <li>If I saw the same setup again, would I take the same trade the same way?</li>
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_review_card(row):
    review = generate_trade_review(row)

    ticker = html.escape(str(row.get("ticker", "N/A")))
    thesis = html.escape(str(row.get("thesis", "unknown")))
    buy_date = format_date(row.get("buy_date"))
    sell_date = format_date(row.get("sell_date"))

    category = html.escape(review["category"])
    card_class = html.escape(review["card_class"])
    symbol = html.escape(review["symbol"])
    headline = html.escape(review["headline"])
    insight = html.escape(review["insight"])

    actual_return = get_float(row, "return_pct")
    benchmark_return = get_float(row, "benchmark_return_pct")
    excess_return = get_float(row, "excess_return_pct")
    missed_5d = get_float(row, "missed_upside_5d_pct")
    missed_10d = get_float(row, "missed_upside_10d_pct")
    missed_20d = get_float(row, "missed_upside_20d_pct")
    avoided_downside_20d = get_float(row, "avoided_downside_20d_pct")
    entry_runup_5d = get_float(row, "entry_runup_5d_pct")
    max_drawdown = get_float(row, "max_drawdown_during_trade_pct")

    quantity = html.escape(str(row.get("quantity", "N/A")))
    holding_days = html.escape(str(row.get("holding_days", "N/A")))

    tags_html = "".join(
        f'<span class="review-tag">{html.escape(tag)}</span>'
        for tag in review["tags"]
    )

    card_html = (
        f'<div class="review-card {card_class}">'
        f'<div class="review-topline">'
        f'<div>'
        f'<div class="review-ticker">{ticker}</div>'
        f'<div class="review-dates">{buy_date} → {sell_date} · Thesis: {thesis}</div>'
        f'</div>'
        f'<div class="verdict-pill"><span class="verdict-symbol">{symbol}</span> {category}</div>'
        f'</div>'
        f'<div class="review-headline">{headline}</div>'
        f'<div class="review-grid">'
        f'<div class="mini-stat"><div class="mini-label">Actual return</div><div class="mini-value">{format_pct(actual_return)}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Benchmark return</div><div class="mini-value">{format_pct(benchmark_return)}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Excess vs benchmark</div><div class="mini-value">{format_pct(excess_return)}</div></div>'
        f'</div>'
        f'<div class="review-grid">'
        f'<div class="mini-stat"><div class="mini-label">Missed upside, 5D</div><div class="mini-value">{format_pct(missed_5d)}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Missed upside, 10D</div><div class="mini-value">{format_pct(missed_10d)}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Missed upside, 20D</div><div class="mini-value">{format_pct(missed_20d)}</div></div>'
        f'</div>'
        f'<div class="review-grid">'
        f'<div class="mini-stat"><div class="mini-label">Avoided downside, 20D</div><div class="mini-value">{format_pct(avoided_downside_20d)}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Entry run-up, prior 5D</div><div class="mini-value">{format_pct(entry_runup_5d)}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Max drawdown while held</div><div class="mini-value">{format_pct(max_drawdown)}</div></div>'
        f'</div>'
        f'<div class="review-grid">'
        f'<div class="mini-stat"><div class="mini-label">Quantity</div><div class="mini-value">{quantity}</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Holding period</div><div class="mini-value">{holding_days} days</div></div>'
        f'<div class="mini-stat"><div class="mini-label">Decision type</div><div class="mini-value">Exit review</div></div>'
        f'</div>'
        f'<div class="insight-box">'
        f'<div class="insight-title">TradeLens insight</div>'
        f'<div class="review-comment">{insight}</div>'
        f'</div>'
        f'<div class="tag-row">{tags_html}</div>'
        f'</div>'
    )

    st.markdown(card_html, unsafe_allow_html=True)


blank_template_csv = """date,ticker,action,quantity,price,thesis
"""

sample_template_csv = """date,ticker,action,quantity,price,thesis
2024-01-08,AAPL,BUY,10,185.50,growth
2024-01-22,AAPL,SELL,10,193.20,growth
2024-02-02,MSFT,BUY,6,410.30,value
2024-02-08,MSFT,SELL,6,405.10,value
2024-02-12,NVDA,BUY,8,72.50,momentum
2024-03-01,NVDA,SELL,8,82.40,momentum
2024-03-06,TSLA,BUY,7,176.80,speculation
2024-03-12,TSLA,SELL,7,168.20,speculation
2024-04-01,META,BUY,5,491.00,growth
2024-04-19,META,SELL,5,481.50,growth
2024-05-06,AMZN,BUY,8,186.40,value
2024-05-31,AMZN,SELL,8,179.80,value
2024-06-10,GOOGL,BUY,10,175.30,growth
2024-06-21,GOOGL,SELL,10,180.10,growth
2024-07-01,AMD,BUY,9,160.50,momentum
2024-07-09,AMD,SELL,9,171.20,momentum
2024-08-05,NVDA,BUY,5,98.60,momentum
2024-08-09,NVDA,SELL,5,104.50,momentum
2024-09-03,AAPL,BUY,12,222.40,long-term growth
2024-09-06,AAPL,SELL,12,220.10,long-term growth
2024-10-01,MSFT,BUY,6,420.70,value
2024-10-24,MSFT,SELL,6,424.30,value
2024-11-04,TSLA,BUY,6,242.20,momentum
2024-11-15,TSLA,SELL,6,320.00,momentum
2024-12-02,AMZN,BUY,7,210.50,growth
2024-12-13,AMZN,SELL,7,227.70,growth
"""


st.markdown(
    """
    <div class="hero-panel">
        <div class="hero-kicker">Post-trade review engine</div>
        <div class="hero-title">TradeLens</div>
        <div class="hero-subtitle">
            Upload a trading log and review your completed decisions with benchmark context,
            post-exit movement, thesis consistency, and narrative insights.
        </div>
        <div class="hero-note">
            Educational tool only. TradeLens reviews past simulated or historical trades;
            it does not give buy/sell recommendations or predict future stock performance.
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

st.markdown('<div class="section-title">Starter files</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="section-note">Download a blank file to enter your own trades, or use the larger sample file to test the review engine.</div>',
    unsafe_allow_html=True,
)

col1, col2 = st.columns(2, gap="large")

with col1:
    st.markdown(
        """
        <div class="download-card">
            <div class="download-card-title">Blank template</div>
            <div class="download-card-text">
                Use this if you want to manually enter your own trades in the standard TradeLens format.
                Keep the column names unchanged.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.download_button(
        label="Download blank CSV template",
        data=blank_template_csv,
        file_name="tradelens_blank_template.csv",
        mime="text/csv",
    )

with col2:
    st.markdown(
        """
        <div class="download-card">
            <div class="download-card-title">Large sample file</div>
            <div class="download-card-text">
                Use this to test multiple categories such as strong execution, early-exit candidates,
                weak outcomes, and thesis mismatches.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.download_button(
        label="Download large sample CSV",
        data=sample_template_csv,
        file_name="tradelens_large_sample_trades.csv",
        mime="text/csv",
    )

st.markdown('<div class="section-title">Upload your trade file</div>', unsafe_allow_html=True)
st.markdown(
    """
    <div class="section-note">
        Accepted formats: CSV or Excel. TradeLens can recognize common column names such as
        date / trade date, ticker / symbol, action / side, quantity / qty / shares, and price / fill price.
    </div>
    """,
    unsafe_allow_html=True,
)

uploaded_file = st.file_uploader("Upload CSV or Excel", type=["csv", "xlsx"])

if uploaded_file is not None:
    try:
        raw_df = load_trade_file(uploaded_file)
        standardized_df, mapping_report = standardize_trade_columns(raw_df)
        clean_df = normalize_trade_data(standardized_df)
        completed_df = match_trades_fifo(clean_df)

        if not completed_df.empty:
            metric_col1, metric_col2, metric_col3, metric_col4 = st.columns(4)

            total_trades = len(completed_df)
            profitable_trade_rate = (completed_df["return_pct"] > 0).mean() * 100
            avg_return = completed_df["return_pct"].mean()
            avg_holding_days = completed_df["holding_days"].mean()

            metric_col1.metric("Completed trades", total_trades)
            metric_col2.metric("Profitable trade rate", f"{profitable_trade_rate:.1f}%")
            metric_col3.metric("Avg return", f"{avg_return:.2f}%")
            metric_col4.metric("Avg holding days", f"{avg_holding_days:.1f}")

        render_market_analysis_guide()

        tab1, tab2, tab3, tab4, tab5 = st.tabs(
            ["Raw upload", "Cleaned data", "Completed trades", "Market analysis", "Open positions"]
        )

        with tab1:
            st.subheader("Raw uploaded data")
            st.dataframe(raw_df, use_container_width=True)

            with st.expander("Detected column mapping"):
                if mapping_report:
                    st.json(mapping_report)
                else:
                    st.info("No automatic column mapping was needed or detected.")

            with st.expander("Standardized data before final cleaning"):
                st.dataframe(standardized_df, use_container_width=True)

        with tab2:
            st.subheader("Cleaned trade data")
            display_clean_df = format_display_table(
                clean_df,
                date_columns=["date"],
                decimals=2,
            )
            st.dataframe(display_clean_df, use_container_width=True)

        with tab3:
            st.subheader("Completed trades")

            if not completed_df.empty:
                display_completed_df = format_display_table(
                    completed_df,
                    date_columns=["buy_date", "sell_date"],
                    decimals=2,
                )
                st.dataframe(display_completed_df, use_container_width=True)
            else:
                st.info("No completed trades found yet. Make sure each SELL has a previous BUY for the same ticker.")

        with tab4:
            st.subheader("Market analysis")
            st.markdown(
                '<div class="section-note">Review completed exit decisions in chronological order, similar to a game review. Use the arrows to move through each trade decision.</div>',
                unsafe_allow_html=True,
            )

            st.markdown('<div class="helper-button-row">', unsafe_allow_html=True)
            if hasattr(st, "popover"):
                with st.popover("What do these review labels mean?"):
                    render_review_glossary()
            else:
                with st.expander("What do these review labels mean?"):
                    render_review_glossary()
            st.markdown('</div>', unsafe_allow_html=True)

            if not completed_df.empty:
                with st.spinner("Fetching market data and generating TradeLens reviews..."):
                    analyzed_df = analyze_completed_trades(completed_df)
                    analyzed_df = add_review_columns(analyzed_df)

                analyzed_df = analyzed_df.copy()
                analyzed_df["buy_date_sort"] = pd.to_datetime(analyzed_df["buy_date"], errors="coerce")
                analyzed_df["sell_date_sort"] = pd.to_datetime(analyzed_df["sell_date"], errors="coerce")

                analyzed_df = analyzed_df.sort_values(
                    ["sell_date_sort", "buy_date_sort", "ticker"]
                ).reset_index(drop=True)

                summary_col1, summary_col2 = st.columns([1, 2], gap="large")

                with summary_col1:
                    st.markdown("#### Review distribution")
                    category_counts = (
                        analyzed_df["review_category"]
                        .value_counts()
                        .reset_index()
                    )
                    category_counts.columns = ["category", "count"]
                    st.dataframe(category_counts, use_container_width=True, hide_index=True)

                with summary_col2:
                    st.markdown("#### Review controls")
                    ticker_options = ["All tickers"] + sorted(
                        analyzed_df["ticker"].dropna().unique().tolist()
                    )
                    selected_ticker = st.selectbox("Filter by ticker", ticker_options)

                    category_options = ["All categories"] + sorted(
                        analyzed_df["review_category"].dropna().unique().tolist()
                    )
                    selected_category = st.selectbox("Filter by review category", category_options)

                if selected_ticker == "All tickers":
                    review_df = analyzed_df.copy()
                else:
                    review_df = analyzed_df[analyzed_df["ticker"] == selected_ticker].copy()

                if selected_category != "All categories":
                    review_df = review_df[review_df["review_category"] == selected_category].copy()

                review_df = review_df.reset_index(drop=True)

                filter_key = f"{selected_ticker}|{selected_category}"
                if st.session_state.get("last_market_filter_key") != filter_key:
                    st.session_state.market_review_index = 0
                    st.session_state.last_market_filter_key = filter_key

                if "market_review_index" not in st.session_state:
                    st.session_state.market_review_index = 0

                if st.session_state.market_review_index >= len(review_df):
                    st.session_state.market_review_index = 0

                if len(review_df) > 0:
                    nav_col1, nav_col2, nav_col3 = st.columns([1, 3, 1])

                    with nav_col1:
                        if st.button(
                            "← Previous",
                            use_container_width=True,
                            disabled=st.session_state.market_review_index == 0,
                        ):
                            st.session_state.market_review_index -= 1
                            st.rerun()

                    with nav_col2:
                        current_number = st.session_state.market_review_index + 1
                        total_number = len(review_df)
                        current_row = review_df.iloc[st.session_state.market_review_index]
                        review = generate_trade_review(current_row)

                        st.markdown(
                            f"""
                            <div class="nav-status">
                                Trade {current_number} of {total_number} ·
                                {html.escape(str(current_row["ticker"]))} ·
                                {html.escape(review["symbol"])} {html.escape(review["category"])}
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

                    with nav_col3:
                        if st.button(
                            "Next →",
                            use_container_width=True,
                            disabled=st.session_state.market_review_index == len(review_df) - 1,
                        ):
                            st.session_state.market_review_index += 1
                            st.rerun()

                    st.markdown("<br>", unsafe_allow_html=True)

                    render_review_card(current_row)
                    render_shared_reflection_panel()

                    with st.expander("View detailed analysis table"):
                        display_analyzed_df = format_display_table(
                            analyzed_df.drop(
                                columns=["buy_date_sort", "sell_date_sort"],
                                errors="ignore",
                            ),
                            date_columns=["buy_date", "sell_date"],
                            decimals=2,
                        )
                        st.dataframe(display_analyzed_df, use_container_width=True)
                else:
                    st.info("No trades found for the selected filters.")
            else:
                st.info("No completed trades to analyze yet.")

        with tab5:
            st.subheader("Open positions")
            st.markdown(
                """
                <div class="section-note">
                    Review positions that are still being held. TradeLens estimates unrealized P/L using the latest available daily close,
                    then adds benchmark context, trend context, drawdown, volatility, and thesis-review questions.
                </div>
                """,
                unsafe_allow_html=True,
            )

            with st.expander("How to read this tab"):
                st.markdown(
                    """
                    **Open positions are not completed trades yet.**  
                    This tab does not say whether to sell or hold. Instead, it answers questions like:

                    - If the position were marked at the latest close, would it currently be a gain or loss?
                    - Is the position outperforming or lagging SPY over the holding period?
                    - Is the short-term trend supportive or weakening?
                    - How far is the stock from breakeven or from its recent high?
                    - What thesis-review questions should the user ask before making an exit decision?
                    """
                )

            with st.spinner("Fetching latest market data and reviewing open positions..."):
                open_positions_df = analyze_open_positions(clean_df)

            if not open_positions_df.empty:
                open_metric_col1, open_metric_col2, open_metric_col3, open_metric_col4 = st.columns(4)

                total_open_positions = len(open_positions_df)
                total_unrealized_pnl = open_positions_df["unrealized_pnl"].dropna().sum()
                avg_unrealized_return = open_positions_df["unrealized_return_pct"].dropna().mean()
                profitable_open_rate = (
                    (open_positions_df["unrealized_return_pct"] > 0).mean() * 100
                    if "unrealized_return_pct" in open_positions_df.columns
                    else 0
                )

                open_metric_col1.metric("Open positions", total_open_positions)
                open_metric_col2.metric("Total unrealized P/L", format_signed_dollar(total_unrealized_pnl))
                open_metric_col3.metric("Avg unrealized return", format_pct(avg_unrealized_return))
                open_metric_col4.metric("Profitable positions", f"{profitable_open_rate:.1f}%")

                summary_col1, summary_col2 = st.columns([1, 2], gap="large")

                with summary_col1:
                    st.markdown("#### Open-position distribution")
                    category_counts = (
                        open_positions_df["open_review_category"]
                        .value_counts()
                        .reset_index()
                    )
                    category_counts.columns = ["category", "count"]
                    st.dataframe(category_counts, use_container_width=True, hide_index=True)

                with summary_col2:
                    st.markdown("#### Review controls")

                    open_ticker_options = ["All tickers"] + sorted(
                        open_positions_df["ticker"].dropna().unique().tolist()
                    )
                    selected_open_ticker = st.selectbox(
                        "Filter open positions by ticker",
                        open_ticker_options,
                        key="open_ticker_filter",
                    )

                    open_category_options = ["All categories"] + sorted(
                        open_positions_df["open_review_category"].dropna().unique().tolist()
                    )
                    selected_open_category = st.selectbox(
                        "Filter open positions by review category",
                        open_category_options,
                        key="open_category_filter",
                    )

                if selected_open_ticker == "All tickers":
                    open_review_df = open_positions_df.copy()
                else:
                    open_review_df = open_positions_df[
                        open_positions_df["ticker"] == selected_open_ticker
                    ].copy()

                if selected_open_category != "All categories":
                    open_review_df = open_review_df[
                        open_review_df["open_review_category"] == selected_open_category
                    ].copy()

                open_review_df = open_review_df.sort_values(
                    ["open_review_category", "ticker"]
                ).reset_index(drop=True)

                open_filter_key = f"{selected_open_ticker}|{selected_open_category}"
                if st.session_state.get("last_open_filter_key") != open_filter_key:
                    st.session_state.open_position_index = 0
                    st.session_state.last_open_filter_key = open_filter_key

                if "open_position_index" not in st.session_state:
                    st.session_state.open_position_index = 0

                if st.session_state.open_position_index >= len(open_review_df):
                    st.session_state.open_position_index = 0

                if len(open_review_df) > 0:
                    open_nav_col1, open_nav_col2, open_nav_col3 = st.columns([1, 3, 1])

                    with open_nav_col1:
                        if st.button(
                            "← Previous position",
                            use_container_width=True,
                            disabled=st.session_state.open_position_index == 0,
                        ):
                            st.session_state.open_position_index -= 1
                            st.rerun()

                    with open_nav_col2:
                        current_open_number = st.session_state.open_position_index + 1
                        total_open_number = len(open_review_df)
                        current_open_row = open_review_df.iloc[st.session_state.open_position_index]

                        st.markdown(
                            f"""
                            <div class="nav-status">
                                Open position {current_open_number} of {total_open_number} ·
                                {html.escape(str(current_open_row["ticker"]))} ·
                                {html.escape(str(current_open_row["open_symbol"]))}
                                {html.escape(str(current_open_row["open_review_category"]))}
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

                    with open_nav_col3:
                        if st.button(
                            "Next position →",
                            use_container_width=True,
                            disabled=st.session_state.open_position_index == len(open_review_df) - 1,
                        ):
                            st.session_state.open_position_index += 1
                            st.rerun()

                    st.markdown("<br>", unsafe_allow_html=True)

                    render_open_position_card(current_open_row)
                    render_open_position_questions(current_open_row)

                    with st.expander("View detailed open-position table"):
                        display_open_positions_df = format_display_table(
                            open_positions_df,
                            date_columns=["first_buy_date", "latest_buy_date", "latest_price_date"],
                            decimals=2,
                        )
                        st.dataframe(display_open_positions_df, use_container_width=True)

                else:
                    st.info("No open positions found for the selected filters.")

            else:
                st.info(
                    "No open positions found. This usually means every BUY was fully matched with a later SELL."
                )

    except Exception as e:
        st.error(f"Something went wrong while processing the file: {e}")

else:
    st.info("Start by uploading a trade file, or download the large sample CSV file for reference.")
