import html
import json
import os
import uuid
from datetime import datetime, time, timedelta
from io import StringIO
from urllib.parse import quote_plus

import pandas as pd
import pytz
import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf
from streamlit_autorefresh import st_autorefresh

# =========================================================
# 1. PAGE CONFIG & CONSTANTS
# =========================================================
st.set_page_config(
    page_title="Real-Time Sector & Stock Breakout Scanner",
    page_icon="📈",
    layout="wide",
)

IST = pytz.timezone("Asia/Kolkata")
DAILY_RESET_TIME = time(9, 10)  # 9:10 AM IST
CUSTOM_STOCKS_FILE = "custom_stocks.json"
MAX_CUSTOM_ENTRIES = 1000
TC_TERMINAL_BASE = "https://tradingcharts.co/terminal?symbol="

TIMEFRAMES = ["Daily", "5m", "10m", "15m", "30m", "1h", "4h"]

SIGNAL_OPTIONS = [
    "🚀 STRONG BULL (PDH + 15m)",
    "🔻 STRONG BEAR (PDL + 15m)",
    "🟢 Crossed PDH",
    "🔴 Crossed PDL",
    "🟩 Crossed 15m High",
    "🟥 Crossed 15m Low",
    "⚪ Inside Range",
]

DEFAULT_SECTORS = {
    "NIFTY 50": "^NSEI",
    "NIFTY CEMENT": "NIFTY_CEMENT.NS",
    "NIFTY IT": "^CNXIT",
    "NIFTY AUTO": "^CNXAUTO",
    "NIFTY PHARMA": "^CNXPHARMA",
    "NIFTY FMCG": "^CNXFMCG",
    "NIFTY METAL": "^CNXMETAL",
    "NIFTY REALTY": "^CNXREALTY",
    "NIFTY ENERGY": "^CNXENERGY",
    "NIFTY INFRA": "^CNXINFRA",
    "NIFTY PSU BANK": "^CNXPSUBANK",
    "NIFTY MEDIA": "^CNXMEDIA",
    "NIFTY FIN SERVICE": "NIFTY_FIN_SERVICE.NS",
    "NIFTY PVT BANK": "NIFTY_PVT_BANK.NS",
    "NIFTY HEALTHCARE": "NIFTY_HEALTHCARE.NS",
    "NIFTY CONSUMER DUR": "NIFTY_CONSR_DURBL.NS",
    "NIFTY OIL & GAS": "NIFTY_OIL_AND_GAS.NS",
    "NIFTY FINSEREXBNK": "NIFTY_FINSEREXBNK.NS",
    "NIFTY RAILWAYSPSU": "NIFTY_RAILWAYSPSU.NS",
    "NIFTY MS IT TELCM": "NIFTY_MS_IT_TELCM.NS",
    "NIFTY PSE": "^CNXPSE",
    "NIFTY SERVICES": "^CNXSERVICE",
    "NIFTY CPSE": "CPSE.NS",
    "NIFTY INDIA DEFENCE": "MODEFENCE.NS",
    "NIFTY INDIA MFG": "NIFTY_INDIA_MFG.NS",
    "NIFTY CAPITAL MKT": "NIFTY_CAPITAL_MKT.NS",
    "NIFTY CHEMICALS": "NIFTY_CHEMICALS.NS",
    "NIFTY HOUSING": "NIFTY_HOUSING.NS",
    "NIFTY TRANS & LOG": "NIFTY_TRANS_LOGIS.NS",
}

TC_SYMBOL_OVERRIDES = {
    "^CNXMETAL": "NSEI31:NIFTY METAL",
    "NIFTY METAL": "NSEI31:NIFTY METAL",
    "BPCL.NS": "NSEE526:BPCL",
    "BPCL": "NSEE526:BPCL",
}

DEFAULT_CUSTOM_STOCKS = [
    {"id": "1", "symbol": "RELIANCE.NS", "sector": "Energy & Oil"},
    {"id": "2", "symbol": "RELIANCE.NS", "sector": "Retail & Consumer"},
    {"id": "3", "symbol": "TCS.NS", "sector": "IT Services"},
    {"id": "4", "symbol": "HDFCBANK.NS", "sector": "Private Banks"},
    {"id": "5", "symbol": "INFY.NS", "sector": "IT Services"},
]


def normalize_ticker(raw_symbol: str) -> str:
    sym = str(raw_symbol).strip().upper()
    if not sym:
        return ""
    if not sym.startswith("^") and "." not in sym and "=" not in sym:
        return f"{sym}.NS"
    return sym


def build_tradingcharts_url(ticker: str, display_label: str = "", is_sector: bool = False) -> str:
    clean_ticker = str(ticker).strip().upper()
    clean_label = str(display_label).strip().upper()
    if clean_ticker in TC_SYMBOL_OVERRIDES:
        tc_param = TC_SYMBOL_OVERRIDES[clean_ticker]
    elif clean_label in TC_SYMBOL_OVERRIDES:
        tc_param = TC_SYMBOL_OVERRIDES[clean_label]
    elif is_sector:
        sector_name = clean_label or clean_ticker.lstrip("^").replace("_", " ")
        tc_param = f"NSEI31:{sector_name}"
    elif clean_ticker.endswith(".BO"):
        tc_param = f"BSEE526:{clean_ticker[:-3]}"
    elif clean_ticker.endswith(".NS"):
        tc_param = f"NSEE526:{clean_ticker[:-3]}"
    else:
        tc_param = f"NSEE526:{clean_ticker.lstrip('^')}"
    return f"{TC_TERMINAL_BASE}{quote_plus(tc_param)}"


def load_custom_stocks():
    if os.path.exists(CUSTOM_STOCKS_FILE):
        try:
            with open(CUSTOM_STOCKS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                cleaned = []
                for item in data[:MAX_CUSTOM_ENTRIES]:
                    if isinstance(item, dict) and item.get("symbol"):
                        cleaned.append(
                            {
                                "id": str(item.get("id") or uuid.uuid4())[:8],
                                "symbol": normalize_ticker(item["symbol"]),
                                "sector": str(item.get("sector") or "Uncategorized").strip()
                                or "Uncategorized",
                            }
                        )
                return cleaned
        except Exception:
            pass
    return [item.copy() for item in DEFAULT_CUSTOM_STOCKS]


def save_custom_stocks(entries):
    with open(CUSTOM_STOCKS_FILE, "w", encoding="utf-8") as f:
        json.dump(entries[:MAX_CUSTOM_ENTRIES], f, indent=2)


# =========================================================
# 2. DAILY 9:10 AM IST AUTO-RESET ENGINE
# =========================================================
def get_current_reset_anchor(now_ist: datetime):
    if now_ist.time() >= DAILY_RESET_TIME:
        return now_ist.date()
    return (now_ist - timedelta(days=1)).date()


def check_daily_910_reset():
    now_ist = datetime.now(IST)
    active_anchor = get_current_reset_anchor(now_ist)

    if "last_auto_reset_date" not in st.session_state:
        st.session_state.last_auto_reset_date = active_anchor
        st.session_state.last_auto_reset_ts = None

    if "sectors" not in st.session_state:
        st.session_state.sectors = DEFAULT_SECTORS.copy()

    if "custom_stocks" not in st.session_state:
        st.session_state.custom_stocks = load_custom_stocks()

    if st.session_state.last_auto_reset_date != active_anchor:
        st.cache_data.clear()
        st.session_state.sectors = DEFAULT_SECTORS.copy()
        st.session_state.last_auto_reset_date = active_anchor
        st.session_state.last_auto_reset_ts = now_ist.strftime("%d %b %Y, %I:%M:%S %p IST")


check_daily_910_reset()


# =========================================================
# 3. SIDEBAR: REFRESH, MANUAL RESET & SECTOR CONTROLS
# =========================================================
with st.sidebar:
    st.header("Dashboard Controls")
    if st.button("Refresh Market Data Now", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    auto_refresh = st.toggle("Live Auto-Refresh", value=True)
    refresh_interval = st.slider(
        "Refresh Interval (seconds)", min_value=30, max_value=300, value=60, step=15
    )
    if auto_refresh:
        st_autorefresh(interval=refresh_interval * 1000, key="datarefresh")

    st.info("**Daily Auto-Reset:** Enabled for **9:10 AM IST** (custom stock list is preserved).")
    if st.session_state.get("last_auto_reset_ts"):
        st.caption(f"Last 9:10 AM reset ran: {st.session_state.last_auto_reset_ts}")

    st.divider()
    st.subheader("+ Add Sector (Tab 1)")
    new_name = st.text_input("Sector Display Name", placeholder="e.g., NIFTY BANK")
    new_ticker = st.text_input("Yahoo Ticker", placeholder="e.g., ^NSEBANK")
    if st.button("Add Sector", use_container_width=True):
        if new_name and new_ticker:
            st.session_state.sectors[new_name.strip()] = new_ticker.strip()
            st.success(f"Added {new_name.strip()}")
            st.rerun()

    st.divider()
    st.subheader("Remove / Reset Sectors (Tab 1)")
    to_remove = st.multiselect(
        "Select sectors to remove:",
        options=list(st.session_state.sectors.keys()),
    )
    if st.button("Remove Selected Sectors", use_container_width=True):
        for item in to_remove:
            del st.session_state.sectors[item]
        st.rerun()

    if st.button("Reset Default Sectors", use_container_width=True):
        st.session_state.sectors = DEFAULT_SECTORS.copy()
        st.rerun()


# =========================================================
# 4. MARKET METRICS ENGINE (SHARED BY SECTORS & STOCKS)
# =========================================================
def compute_metrics_for_ticker(df: pd.DataFrame):
    if df is None or isinstance(df, pd.Series):
        return None
    df = df.dropna(how="all")
    if df.empty or len(df) < 5:
        return None

    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC").tz_convert(IST)
    else:
        df.index = df.index.tz_convert(IST)

    df = df.copy()
    df["Date"] = df.index.date
    unique_dates = sorted(df["Date"].unique())
    if len(unique_dates) < 2:
        return None

    today_date = unique_dates[-1]
    prev_date = unique_dates[-2]
    today_df = df[df["Date"] == today_date]
    prev_df = df[df["Date"] == prev_date]
    if today_df.empty or prev_df.empty:
        return None

    ltp = float(today_df["Close"].iloc[-1])
    prev_close = float(prev_df["Close"].iloc[-1])
    pdh = float(prev_df["High"].max())
    pdl = float(prev_df["Low"].min())

    orb_df = today_df.between_time(time(9, 15), time(9, 29))
    if not orb_df.empty:
        orb_high = float(orb_df["High"].max())
        orb_low = float(orb_df["Low"].min())
    else:
        orb_high = float(today_df["High"].iloc[0])
        orb_low = float(today_df["Low"].iloc[0])

    above_pdh = ltp > pdh
    below_pdl = ltp < pdl
    above_orb = ltp > orb_high
    below_orb = ltp < orb_low

    if above_pdh and above_orb:
        signal = SIGNAL_OPTIONS[0]
    elif below_pdl and below_orb:
        signal = SIGNAL_OPTIONS[1]
    elif above_pdh:
        signal = SIGNAL_OPTIONS[2]
    elif below_pdl:
        signal = SIGNAL_OPTIONS[3]
    elif above_orb:
        signal = SIGNAL_OPTIONS[4]
    elif below_orb:
        signal = SIGNAL_OPTIONS[5]
    else:
        signal = SIGNAL_OPTIONS[6]

    def pct_change_bars(bars_back: int) -> float:
        if len(df) > bars_back:
            past_price = float(df["Close"].iloc[-(bars_back + 1)])
            if past_price != 0:
                return ((ltp - past_price) / past_price) * 100
        return 0.0

    has_vol = "Volume" in df.columns
    vol_series = df["Volume"].fillna(0) if has_vol else pd.Series(0, index=df.index)
    today_vol = float(vol_series[df["Date"] == today_date].sum())
    prev_day_vol = float(vol_series[df["Date"] == prev_date].sum())
    daily_vol_pct = ((today_vol - prev_day_vol) / prev_day_vol) * 100 if prev_day_vol > 0 else 0.0
    daily_vol_ltp = today_vol * ltp

    def window_vol_and_pct(bars_count: int):
        if len(vol_series) >= bars_count:
            curr_v = float(vol_series.iloc[-bars_count:].sum())
        else:
            curr_v = float(vol_series.sum())
        if len(vol_series) >= bars_count * 2:
            prev_v = float(vol_series.iloc[-(bars_count * 2) : -bars_count].sum())
            v_pct = ((curr_v - prev_v) / prev_v) * 100 if prev_v > 0 else 0.0
        else:
            v_pct = 0.0
        return int(round(curr_v)), round(v_pct, 2)

    v5, vp5 = window_vol_and_pct(1)
    v10, vp10 = window_vol_and_pct(2)
    v15, vp15 = window_vol_and_pct(3)
    v30, vp30 = window_vol_and_pct(6)
    v1h, vp1h = window_vol_and_pct(12)
    v4h, vp4h = window_vol_and_pct(48)

    return {
        "LTP": round(ltp, 2),
        "Signal": signal,
        "PDH Status": "Above PDH" if above_pdh else ("Below PDL" if below_pdl else "Inside"),
        "15m ORB Status": "Above 15m H" if above_orb else ("Below 15m L" if below_orb else "Inside"),
        "PDH": round(pdh, 2),
        "PDL": round(pdl, 2),
        "15m High": round(orb_high, 2),
        "15m Low": round(orb_low, 2),
        "Daily %": round(((ltp - prev_close) / prev_close) * 100, 2) if prev_close else 0.0,
        "Daily Vol": int(round(today_vol)),
        "Daily Vol %": round(daily_vol_pct, 2),
        "Daily Vol * LTP": round(daily_vol_ltp, 2),
        "5m %": round(pct_change_bars(1), 2),
        "5m Vol": v5,
        "5m Vol %": vp5,
        "10m %": round(pct_change_bars(2), 2),
        "10m Vol": v10,
        "10m Vol %": vp10,
        "15m %": round(pct_change_bars(3), 2),
        "15m Vol": v15,
        "15m Vol %": vp15,
        "30m %": round(pct_change_bars(6), 2),
        "30m Vol": v30,
        "30m Vol %": vp30,
        "1h %": round(pct_change_bars(12), 2),
        "1h Vol": v1h,
        "1h Vol %": vp1h,
        "4h %": round(pct_change_bars(48), 2),
        "4h Vol": v4h,
        "4h Vol %": vp4h,
    }


def _extract_ticker_df(
    raw_df: pd.DataFrame, ticker: str, total_tickers: int
) -> pd.DataFrame | None:
    if raw_df is None or raw_df.empty:
        return None
    if isinstance(raw_df.columns, pd.MultiIndex):
        lvl0 = raw_df.columns.get_level_values(0)
        lvl1 = raw_df.columns.get_level_values(1)
        if ticker in lvl0:
            return raw_df[ticker]
        if ticker in lvl1:
            return raw_df.xs(ticker, level=1, axis=1)
        return None
    if total_tickers == 1:
        return raw_df
    return None


@st.cache_data(ttl=55)
def fetch_batch_metrics(unique_tickers_tuple: tuple):
    tickers = list(unique_tickers_tuple)
    if not tickers:
        return {}

    raw_5m = yf.download(
        tickers=tickers,
        period="5d",
        interval="5m",
        group_by="ticker",
        progress=False,
        threads=True,
    )

    metrics_map = {}
    for ticker in tickers:
        try:
            df = _extract_ticker_df(raw_5m, ticker, len(tickers))
            computed = compute_metrics_for_ticker(df)
            if computed:
                metrics_map[ticker] = computed
        except Exception:
            continue
    return metrics_map


def build_sectors_df(sector_dict: dict, metrics_map: dict) -> pd.DataFrame:
    rows = []
    for name, ticker in sector_dict.items():
        m = metrics_map.get(ticker)
        if m:
            rows.append(
                {
                    "Sector": name,
                    "TC Chart": build_tradingcharts_url(ticker, display_label=name, is_sector=True),
                    "Ticker": ticker,
                    **m,
                }
            )
    return pd.DataFrame(rows)


def build_custom_stocks_df(entries: list, metrics_map: dict) -> pd.DataFrame:
    rows = []
    for item in entries:
        sym = item["symbol"]
        sec = item["sector"]
        m = metrics_map.get(sym)
        if m:
            rows.append(
                {
                    "Entry ID": item["id"],
                    "Stock": sym,
                    "Symbol": sym,
                    "TC Chart": build_tradingcharts_url(sym, display_label=sym, is_sector=False),
                    "Sector": sec,
                    **m,
                }
            )
    return pd.DataFrame(rows)


# =========================================================
# 5. FILTERING, SORTING & FROZEN-COLUMN TABLE RENDERER
# =========================================================
PCT_COLS = [f"{tf} %" for tf in TIMEFRAMES]
VOL_NUM_COLS = [f"{tf} Vol" for tf in TIMEFRAMES]
VOL_PCT_COLS = [f"{tf} Vol %" for tf in TIMEFRAMES]
PRICE_COLS = ["LTP", "PDH", "PDL", "15m High", "15m Low"]
FORMULA_VAL_COLS = ["Daily Vol * LTP"]

COMBINED_TF_ORDERED_COLS = (
    ["Stock", "TC Chart", "Sector", "Signal"]
    + ["Daily %", "Daily Vol", "Daily Vol %", "Daily Vol * LTP"]
    + [f"{tf} Vol %" for tf in TIMEFRAMES if tf != "Daily"]
    + [
        col
        for tf in TIMEFRAMES
        if tf != "Daily"
        for col in (f"{tf} %", f"{tf} Vol")
    ]
    + ["LTP", "PDH Status", "15m ORB Status", "PDH", "PDL", "15m High", "15m Low"]
)

SECTOR_ORDERED_COLS = (
    ["Sector", "TC Chart", "Ticker", "Signal"]
    + PCT_COLS
    + ["LTP", "PDH Status", "15m ORB Status", "PDH", "PDL", "15m High", "15m Low"]
)

FROZEN_COL_WIDTHS = [190, 130, 165]


def _manual_bounds_filter(
    key_prefix: str,
    col_name: str,
    source_df: pd.DataFrame,
    step: float,
    fmt: str,
) -> tuple[float, float] | None:
    series = pd.to_numeric(source_df.get(col_name, pd.Series(dtype=float)), errors="coerce").dropna()
    if series.empty:
        return None

    data_min = round(float(series.min()), 2)
    data_max = round(float(series.max()), 2)
    if data_min == data_max:
        data_min = round(data_min - 1.0, 2)
        data_max = round(data_max + 1.0, 2)

    min_key = f"{key_prefix}_{col_name}_min"
    max_key = f"{key_prefix}_{col_name}_max"
    bounds_key = f"{key_prefix}_{col_name}_bounds"

    if st.session_state.get(bounds_key) != (data_min, data_max):
        st.session_state[min_key] = data_min
        st.session_state[max_key] = data_max
        st.session_state[bounds_key] = (data_min, data_max)

    c_min, c_max, c_reset = st.columns([2, 2, 1])
    with c_min:
        manual_min = st.number_input(
            f"Min {col_name}",
            value=float(st.session_state[min_key]),
            step=step,
            format=fmt,
            key=min_key,
        )
    with c_max:
        manual_max = st.number_input(
            f"Max {col_name}",
            value=float(st.session_state[max_key]),
            step=step,
            format=fmt,
            key=max_key,
        )
    with c_reset:
        st.write("")
        st.write("")
        if st.button("Reset", key=f"{key_prefix}_{col_name}_reset", use_container_width=True):
            st.session_state[min_key] = data_min
            st.session_state[max_key] = data_max
            st.rerun()

    low_val = min(float(manual_min), float(manual_max))
    high_val = max(float(manual_min), float(manual_max))
    return (low_val, high_val)


def filter_custom_stocks_df(
    df: pd.DataFrame,
    selected_sectors: list[str],
    selected_signals: list[str],
    search_query: str,
    daily_vol_pct_range: tuple[float, float] | None = None,
    daily_vol_ltp_range: tuple[float, float] | None = None,
) -> pd.DataFrame:
    out = df.copy()
    if selected_sectors:
        out = out[out["Sector"].isin(selected_sectors)]
    if selected_signals:
        out = out[out["Signal"].isin(selected_signals)]
    if search_query and search_query.strip():
        q = search_query.strip().upper()
        sym_col = "Stock" if "Stock" in out.columns else "Symbol"
        out = out[out[sym_col].str.upper().str.contains(q, na=False)]
    if daily_vol_pct_range is not None and "Daily Vol %" in out.columns:
        low_pct, high_pct = daily_vol_pct_range
        vol_pct_num = pd.to_numeric(out["Daily Vol %"], errors="coerce")
        out = out[vol_pct_num.between(low_pct, high_pct, inclusive="both")]
    if daily_vol_ltp_range is not None and "Daily Vol * LTP" in out.columns:
        low_val, high_val = daily_vol_ltp_range
        val_num = pd.to_numeric(out["Daily Vol * LTP"], errors="coerce")
        out = out[val_num.between(low_val, high_val, inclusive="both")]
    return out


def render_custom_stock_filters(source_df: pd.DataFrame, key_prefix: str):
    f_col1, f_col2, f_col3 = st.columns([2, 2, 2])
    with f_col1:
        available_sectors = sorted(source_df["Sector"].unique().tolist())
        selected_sectors = st.multiselect(
            "Filter by Sector (select one or more; empty = all):",
            available_sectors,
            key=f"{key_prefix}_sec_filter",
        )
    with f_col2:
        present_signals = [opt for opt in SIGNAL_OPTIONS if opt in source_df["Signal"].unique()]
        selected_signals = st.multiselect(
            "Filter by Breakout / Signal (select one or more; empty = all):",
            present_signals,
            key=f"{key_prefix}_sig_filter",
        )
    with f_col3:
        search_query = st.text_input(
            "Search Stock Symbol:",
            placeholder="e.g., RELIANCE",
            key=f"{key_prefix}_search",
        )

    n_col1, n_col2 = st.columns(2)
    with n_col1:
        selected_vol_range = _manual_bounds_filter(
            key_prefix=key_prefix,
            col_name="Daily Vol %",
            source_df=source_df,
            step=1.0,
            fmt="%.2f",
        )
    with n_col2:
        selected_vol_ltp_range = _manual_bounds_filter(
            key_prefix=key_prefix,
            col_name="Daily Vol * LTP",
            source_df=source_df,
            step=100000.0,
            fmt="%.2f",
        )

    return filter_custom_stocks_df(
        source_df,
        selected_sectors,
        selected_signals,
        search_query,
        daily_vol_pct_range=selected_vol_range,
        daily_vol_ltp_range=selected_vol_ltp_range,
    )


def sort_dataframe_by_column(df: pd.DataFrame, sort_col: str, ascending: bool) -> pd.DataFrame:
    if df.empty or sort_col not in df.columns:
        return df.reset_index(drop=True)

    series = df[sort_col]
    numeric_series = pd.to_numeric(series, errors="coerce")
    if numeric_series.notna().any():
        sort_key = numeric_series.fillna(float("-inf") if ascending else float("inf"))
        return (
            df.assign(_sort_key=sort_key)
            .sort_values(by="_sort_key", ascending=ascending, kind="mergesort")
            .drop(columns=["_sort_key"])
            .reset_index(drop=True)
        )

    return df.sort_values(
        by=sort_col,
        ascending=ascending,
        key=lambda s: s.astype(str).str.lower(),
        kind="mergesort",
    ).reset_index(drop=True)


def _format_cell_value(col_name: str, val, color_signed_cols: set[str]):
    if pd.isna(val):
        return "", ""

    if col_name == "TC Chart":
        safe_url = html.escape(str(val), quote=True)
        link_html = (
            f'<a href="{safe_url}" target="_blank" rel="noopener noreferrer" '
            f'style="color:#60a5fa;text-decoration:none;font-weight:600;">Open Chart ↗</a>'
        )
        return link_html, ""

    if col_name in PRICE_COLS:
        try:
            return f"{float(val):.2f}", ""
        except (TypeError, ValueError):
            return html.escape(str(val)), ""

    if col_name in FORMULA_VAL_COLS:
        try:
            return f"{float(val):,.2f}", ""
        except (TypeError, ValueError):
            return html.escape(str(val)), ""

    if col_name in PCT_COLS or col_name in VOL_PCT_COLS:
        try:
            num = float(val)
            style = ""
            if col_name in color_signed_cols:
                if num > 0:
                    style = "color:#4ade80;font-weight:600;"
                elif num < 0:
                    style = "color:#f87171;font-weight:600;"
            return f"{num:+.2f}%", style
        except (TypeError, ValueError):
            return html.escape(str(val)), ""

    if col_name in VOL_NUM_COLS:
        try:
            return f"{int(round(float(val))):,}", ""
        except (TypeError, ValueError):
            return html.escape(str(val)), ""

    return html.escape(str(val)), ""


def render_scanner_table(
    df: pd.DataFrame,
    height: int = 600,
    include_pct_cols: bool = True,
    include_volume_cols: bool = False,
    table_key: str = "scanner_tbl",
):
    if df.empty:
        st.info("No rows match the current filter.")
        return

    cols = list(df.columns)
    color_signed_cols = set()
    if include_pct_cols:
        color_signed_cols.update(c for c in PCT_COLS if c in cols)
    if include_volume_cols:
        color_signed_cols.update(c for c in VOL_PCT_COLS if c in cols)

    offsets = [0, FROZEN_COL_WIDTHS[0], FROZEN_COL_WIDTHS[0] + FROZEN_COL_WIDTHS[1]]
    sticky_rules = []
    for idx in range(min(3, len(cols))):
        w = FROZEN_COL_WIDTHS[idx]
        left_px = offsets[idx]
        sticky_rules.append(
            f"""
            #{table_key} th:nth-child({idx + 1}),
            #{table_key} td:nth-child({idx + 1}) {{
                position: sticky;
                left: {left_px}px;
                min-width: {w}px;
                max-width: {w}px;
                z-index: 2;
            }}
            #{table_key} th:nth-child({idx + 1}) {{
                background-color: #1e293b;
                color: #f8fafc;
                z-index: 4;
            }}
            #{table_key} td:nth-child({idx + 1}) {{
                background-color: #0f172a;
                color: #f8fafc;
            }}
            """
        )

    if len(cols) >= 3:
        sticky_rules.append(
            f"""
            #{table_key} th:nth-child(3),
            #{table_key} td:nth-child(3) {{
                border-right: 2px solid #475569;
            }}
            """
        )

    th_cells = []
    for idx, col in enumerate(cols):
        w_style = (
            f"min-width:{FROZEN_COL_WIDTHS[idx]}px;max-width:{FROZEN_COL_WIDTHS[idx]}px;"
            if idx < 3
            else "min-width: 115px;"
        )
        safe_col = html.escape(str(col))
        th_cells.append(
            f'<th data-col-idx="{idx}" style="{w_style}" title="Click to sort by {safe_col}">'
            f'<span class="th-label">{safe_col}</span> <span class="sort-ind"></span></th>'
        )

    body_rows = []
    for _, row in df.iterrows():
        td_cells = []
        for idx, col in enumerate(cols):
            cell_text, extra_style = _format_cell_value(col, row[col], color_signed_cols)
            align = "left" if idx < 4 or col in ("PDH Status", "15m ORB Status") else "right"
            td_cells.append(f'<td style="text-align:{align};{extra_style}">{cell_text}</td>')
        body_rows.append(f"<tr>{''.join(td_cells)}</tr>")

    doc_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
body {{
    margin: 0;
    padding: 0;
    background: transparent;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}}
#{table_key}_wrap {{
    max-height: {height - 12}px;
    overflow: auto;
    border: 1px solid #334155;
    border-radius: 8px;
    background-color: #0f172a;
}}
#{table_key} {{
    border-collapse: separate;
    border-spacing: 0;
    width: max-content;
    min-width: 100%;
    font-size: 0.85rem;
    color: #f8fafc;
}}
#{table_key} thead th {{
    position: sticky;
    top: 0;
    background-color: #1e293b;
    color: #f8fafc;
    padding: 8px 10px;
    border-bottom: 1px solid #475569;
    white-space: nowrap;
    z-index: 3;
    text-align: left;
    cursor: pointer;
    user-select: none;
}}
#{table_key} thead th:hover {{
    background-color: #334155;
}}
#{table_key} thead th .sort-ind {{
    font-size: 0.78rem;
    opacity: 0.85;
    margin-left: 4px;
}}
#{table_key} tbody td {{
    padding: 7px 10px;
    border-bottom: 1px solid #1e293b;
    white-space: nowrap;
    background-color: #0f172a;
}}
#{table_key} tbody tr:hover td {{
    background-color: #172554;
}}
{"".join(sticky_rules)}
#{table_key} tbody tr:hover td:nth-child(1),
#{table_key} tbody tr:hover td:nth-child(2),
#{table_key} tbody tr:hover td:nth-child(3) {{
    background-color: #172554;
}}
</style>
</head>
<body>
<div id="{table_key}_wrap">
<table id="{table_key}">
<thead><tr>{"".join(th_cells)}</tr></thead>
<tbody>{"".join(body_rows)}</tbody>
</table>
</div>
<script>
(function() {{
    const table = document.getElementById("{table_key}");
    if (!table) return;

    function parseCellValue(cell) {{
        if (!cell) return {{ isNum: false, val: "" }};
        const link = cell.querySelector("a");
        const raw = (link ? link.href : cell.textContent || "").trim();
        if (!raw) return {{ isNum: false, val: "" }};
        const cleaned = raw.replace(/%/g, "").replace(/,/g, "").replace(/^\\+/, "").trim();
        if (/^[+-]?\\d+(\\.\\d+)?$/.test(cleaned)) {{
            return {{ isNum: true, val: parseFloat(cleaned) }};
        }}
        return {{ isNum: false, val: raw.toLowerCase() }};
    }}

    const headers = Array.from(table.querySelectorAll("thead th"));
    headers.forEach((th, colIdx) => {{
        th.addEventListener("click", function() {{
            const tbody = table.querySelector("tbody");
            if (!tbody) return;
            const currentDir = th.getAttribute("data-sort-dir");
            const nextAsc = currentDir === "desc";

            headers.forEach((h) => {{
                h.removeAttribute("data-sort-dir");
                const ind = h.querySelector(".sort-ind");
                if (ind) ind.textContent = "";
            }});

            th.setAttribute("data-sort-dir", nextAsc ? "asc" : "desc");
            const ind = th.querySelector(".sort-ind");
            if (ind) ind.textContent = nextAsc ? "▲" : "▼";

            const rows = Array.from(tbody.querySelectorAll("tr"));
            rows.sort((a, b) => {{
                const ca = parseCellValue(a.children[colIdx]);
                const cb = parseCellValue(b.children[colIdx]);
                let cmp = 0;
                if (ca.isNum && cb.isNum) {{
                    cmp = ca.val - cb.val;
                }} else {{
                    cmp = String(ca.val).localeCompare(String(cb.val));
                }}
                return nextAsc ? cmp : -cmp;
            }});

            rows.forEach((r) => tbody.appendChild(r));
        }});
    }});
}})();
</script>
</body>
</html>"""

    components.html(doc_html, height=height, scrolling=False)


def apply_signal_filter(df: pd.DataFrame, filter_choice: str) -> pd.DataFrame:
    if filter_choice == "All Signals":
        return df
    if filter_choice in SIGNAL_OPTIONS:
        return df[df["Signal"] == filter_choice]
    return df


# =========================================================
# 6. HEADER & SINGLE BATCH FETCH ACROSS ALL TABS
# =========================================================
st.title("Real-Time Sector & Stock Breakout Dashboard")
st.caption(
    f"Sectors: **{len(st.session_state.sectors)}** | "
    f"Custom Stock Entries: **{len(st.session_state.custom_stocks)}/{MAX_CUSTOM_ENTRIES}** | "
    f"Auto-Reset: **9:10 AM IST** (Stocks Persisted) | "
    f"Last Updated: **{datetime.now(IST).strftime('%d %b %Y, %I:%M:%S %p IST')}**"
)

all_unique_tickers = tuple(
    sorted(
        set(st.session_state.sectors.values())
        | {item["symbol"] for item in st.session_state.custom_stocks}
    )
)

with st.spinner("Fetching live Yahoo Finance 5m & intraday data..."):
    metrics_map = fetch_batch_metrics(all_unique_tickers)

tab1, tab2, tab3 = st.tabs(
    [
        "Tab 1: Sector Breakout Scanner",
        f"Tab 2: Custom Stock Scanner ({len(st.session_state.custom_stocks)}/{MAX_CUSTOM_ENTRIES})",
        "Tab 3: Top Gainers & Losers",
    ]
)


# =========================================================
# 7. TAB 1: SECTOR BREAKOUT SCANNER
# =========================================================
with tab1:
    sector_df = build_sectors_df(st.session_state.sectors, metrics_map)
    if sector_df.empty:
        st.warning("No sector data available right now. Check ticker symbols or market hours.")
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric(
            "Dual Bullish (PDH + 15m H)",
            int(sector_df["Signal"].str.contains("STRONG BULL").sum()),
        )
        c2.metric(
            "Dual Bearish (PDL + 15m L)",
            int(sector_df["Signal"].str.contains("STRONG BEAR").sum()),
        )
        c3.metric(
            "Above Prev Day High",
            int((sector_df["PDH Status"] == "Above PDH").sum()),
        )
        c4.metric(
            "Below Prev Day Low",
            int((sector_df["PDH Status"] == "Below PDL").sum()),
        )

        t1_filter = st.radio(
            "Filter Sectors by Signal:",
            ["All Signals"] + SIGNAL_OPTIONS,
            horizontal=True,
            key="tab1_filter",
        )

        drop_t1 = [c for c in VOL_NUM_COLS + VOL_PCT_COLS + FORMULA_VAL_COLS if c in sector_df.columns]
        ordered_t1_cols = [c for c in SECTOR_ORDERED_COLS if c in sector_df.columns]
        filtered_t1 = apply_signal_filter(sector_df, t1_filter).drop(columns=drop_t1)[ordered_t1_cols]
        view_t1 = sort_dataframe_by_column(filtered_t1, "Daily %", ascending=False)

        render_scanner_table(
            view_t1,
            height=600,
            include_pct_cols=True,
            include_volume_cols=False,
            table_key="tab1_sector_table",
        )


# =========================================================
# 8. TAB 2: CUSTOM STOCK SCANNER (UP TO 1000 ENTRIES)
# =========================================================
with tab2:
    st.subheader("Manage Custom Stocks & Sectors (Same Stock Allowed in Multiple Sectors)")

    add_col1, add_col2, add_col3 = st.columns([2, 2, 1])
    with add_col1:
        inp_stock = st.text_input(
            "Stock Symbol",
            placeholder="e.g., RELIANCE or RELIANCE.NS",
            key="custom_stock_input",
        )
    with add_col2:
        inp_sector = st.text_input(
            "Sector Name (Any Name / Duplicates Allowed)",
            placeholder="e.g., Momentum Basket or Energy",
            key="custom_sector_input",
        )
    with add_col3:
        st.write("")
        st.write("")
        add_clicked = st.button("+ Add Stock", use_container_width=True, key="btn_add_custom")

    if add_clicked:
        norm_sym = normalize_ticker(inp_stock)
        clean_sec = inp_sector.strip() if inp_sector.strip() else "Uncategorized"
        if not norm_sym:
            st.error("Please enter a valid stock symbol.")
        elif len(st.session_state.custom_stocks) >= MAX_CUSTOM_ENTRIES:
            st.error(
                f"Limit reached ({MAX_CUSTOM_ENTRIES} entries). Remove entries before adding more."
            )
        else:
            st.session_state.custom_stocks.append(
                {
                    "id": str(uuid.uuid4())[:8],
                    "symbol": norm_sym,
                    "sector": clean_sec,
                }
            )
            save_custom_stocks(st.session_state.custom_stocks)
            st.success(f"Added **{norm_sym}** under sector **{clean_sec}**.")
            st.rerun()

    r_col1, r_col2, r_col3 = st.columns([1.5, 1.5, 3])
    with r_col1:
        if st.button(
            "Reset to Default List", use_container_width=True, key="btn_reset_default_stocks"
        ):
            st.session_state.custom_stocks = [item.copy() for item in DEFAULT_CUSTOM_STOCKS]
            save_custom_stocks(st.session_state.custom_stocks)
            st.success("Reset custom stock list to defaults.")
            st.rerun()
    with r_col2:
        if st.button(
            "Clear All Custom Stocks", use_container_width=True, key="btn_clear_all_stocks"
        ):
            st.session_state.custom_stocks = []
            save_custom_stocks(st.session_state.custom_stocks)
            st.warning("Cleared all custom stock entries.")
            st.rerun()

    with st.expander("Bulk Add Stocks (Paste `STOCK, SECTOR` One Per Line - Up to 1000 Total)"):
        st.caption("Example:\n`INFY, IT Sector`\n`INFY, High Beta`\n`HDFCBANK, Banking`")
        bulk_text = st.text_area("Paste rows here:", height=120, key="bulk_stocks_area")
        if st.button("Import Bulk List", key="btn_bulk_import"):
            added_count = 0
            for line in bulk_text.splitlines():
                if len(st.session_state.custom_stocks) >= MAX_CUSTOM_ENTRIES:
                    break
                parts = [p.strip() for p in line.split(",", 1)]
                sym = normalize_ticker(parts[0]) if parts and parts[0] else ""
                sec = parts[1] if len(parts) > 1 and parts[1] else "Uncategorized"
                if sym:
                    st.session_state.custom_stocks.append(
                        {
                            "id": str(uuid.uuid4())[:8],
                            "symbol": sym,
                            "sector": sec,
                        }
                    )
                    added_count += 1
            save_custom_stocks(st.session_state.custom_stocks)
            st.success(f"Imported {added_count} stock-sector rows.")
            st.rerun()

    with st.expander("Export & Import Custom Stock List (CSV / JSON)"):
        ex_col1, ex_col2 = st.columns(2)
        export_df = pd.DataFrame(st.session_state.custom_stocks)
        if export_df.empty:
            export_df = pd.DataFrame(columns=["id", "symbol", "sector"])

        with ex_col1:
            csv_data = export_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="Export List as CSV",
                data=csv_data,
                file_name="custom_stocks_1000.csv",
                mime="text/csv",
                use_container_width=True,
                key="btn_export_csv",
            )
        with ex_col2:
            json_data = json.dumps(st.session_state.custom_stocks, indent=2).encode("utf-8")
            st.download_button(
                label="Export List as JSON",
                data=json_data,
                file_name="custom_stocks_1000.json",
                mime="application/json",
                use_container_width=True,
                key="btn_export_json",
            )

        st.divider()
        import_mode = st.radio(
            "When importing a file:",
            ["Append to existing list (up to 1000)", "Replace existing list"],
            horizontal=True,
            key="import_mode_radio",
        )
        uploaded_file = st.file_uploader(
            "Upload CSV or JSON file (CSV needs 'symbol' and `sector` columns)",
            type=["csv", "json"],
            key="custom_stocks_uploader",
        )
        if uploaded_file is not None and st.button("Import Uploaded File", key="btn_import_file"):
            imported_rows = []
            try:
                if uploaded_file.name.lower().endswith(".json"):
                    raw_json = json.load(uploaded_file)
                    if isinstance(raw_json, list):
                        for item in raw_json:
                            if isinstance(item, dict) and item.get("symbol"):
                                sym = normalize_ticker(item["symbol"])
                                sec = (
                                    str(item.get("sector") or "Uncategorized").strip()
                                    or "Uncategorized"
                                )
                                if sym:
                                    imported_rows.append(
                                        {
                                            "id": str(uuid.uuid4())[:8],
                                            "symbol": sym,
                                            "sector": sec,
                                        }
                                    )
                elif uploaded_file.name.lower().endswith(".csv"):
                    content = uploaded_file.getvalue().decode("utf-8")
                    imp_df = pd.read_csv(StringIO(content))
                    cols_lower = {c.lower().strip(): c for c in imp_df.columns}
                    sym_col = (
                        cols_lower.get("symbol")
                        or cols_lower.get("stock")
                        or cols_lower.get("ticker")
                    )
                    sec_col = cols_lower.get("sector")
                    if not sym_col:
                        st.error("CSV must contain a 'symbol', 'stock', or 'ticker' column.")
                    else:
                        for _, row in imp_df.iterrows():
                            sym = normalize_ticker(row[sym_col])
                            sec = (
                                str(row[sec_col]).strip()
                                if sec_col and pd.notna(row[sec_col]) and str(row[sec_col]).strip()
                                else "Uncategorized"
                            )
                            if sym:
                                imported_rows.append(
                                    {
                                        "id": str(uuid.uuid4())[:8],
                                        "symbol": sym,
                                        "sector": sec,
                                    }
                                )

                if imported_rows:
                    if import_mode.startswith("Replace"):
                        updated = imported_rows[:MAX_CUSTOM_ENTRIES]
                    else:
                        remaining_slots = max(
                            0, MAX_CUSTOM_ENTRIES - len(st.session_state.custom_stocks)
                        )
                        updated = st.session_state.custom_stocks + imported_rows[:remaining_slots]
                    st.session_state.custom_stocks = updated
                    save_custom_stocks(st.session_state.custom_stocks)
                    st.success(
                        f"Imported {len(imported_rows)} rows. Total entries: "
                        f"{len(st.session_state.custom_stocks)}/{MAX_CUSTOM_ENTRIES}."
                    )
                    st.rerun()
            except Exception as e:
                st.error(f"Could not import file: {e}")

    st.divider()
    stock_df = build_custom_stocks_df(st.session_state.custom_stocks, metrics_map)
    if stock_df.empty:
        st.info("No custom stock data displayed yet. Add stocks above or import a CSV/JSON file.")
    else:
        sc1, sc2, sc3, sc4 = st.columns(4)
        sc1.metric("Dual Bullish", int(stock_df["Signal"].str.contains("STRONG BULL").sum()))
        sc2.metric("Dual Bearish", int(stock_df["Signal"].str.contains("STRONG BEAR").sum()))
        sc3.metric("Above PDH", int((stock_df["PDH Status"] == "Above PDH").sum()))
        sc4.metric("Below PDL", int((stock_df["PDH Status"] == "Below PDL").sum()))

        filtered_t2 = render_custom_stock_filters(stock_df, key_prefix="tab2")
        ordered_cols_present = [c for c in COMBINED_TF_ORDERED_COLS if c in filtered_t2.columns]
        combined_t2 = filtered_t2[ordered_cols_present]

        st.subheader(
            "Combined Breakout, Price % & Volume Scanner "
            "(Default: Daily Vol % Descending, First 3 Columns Frozen, Click Any Header to Sort)"
        )
        sorted_t2 = sort_dataframe_by_column(combined_t2, "Daily Vol %", ascending=False)

        render_scanner_table(
            sorted_t2,
            height=620,
            include_pct_cols=True,
            include_volume_cols=True,
            table_key="tab2_combined_table",
        )

        with st.expander("Remove Specific Stock-Sector Entries"):
            entry_labels = {
                f"[{row['Entry ID']}] {row['Stock']} → {row['Sector']}": row["Entry ID"]
                for _, row in stock_df.iterrows()
            }
            selected_to_delete = st.multiselect(
                "Select entries to remove:",
                options=list(entry_labels.keys()),
                key="delete_custom_entries",
            )
            if st.button("Remove Selected Stock Entries", key="btn_delete_custom"):
                ids_to_del = {entry_labels[k] for k in selected_to_delete}
                st.session_state.custom_stocks = [
                    x for x in st.session_state.custom_stocks if x["id"] not in ids_to_del
                ]
                save_custom_stocks(st.session_state.custom_stocks)
                st.rerun()


# =========================================================
# 9. TAB 3: CUSTOM STOCK TOP GAINERS & LOSERS (SEPARATE FILTERS)
# =========================================================
with tab3:
    st.subheader("Custom Stocks - Top Gainers & Top Losers (Separate Filters)")

    if stock_df.empty:
        st.info("No custom stock data available yet. Add stocks or import a list in Tab 2.")
    else:
        ordered_t3_cols = [c for c in COMBINED_TF_ORDERED_COLS if c in stock_df.columns]
        rank_metric_choices = [
            c for c in VOL_PCT_COLS + FORMULA_VAL_COLS + PCT_COLS if c in stock_df.columns
        ]

        st.markdown("### Top Gainers")
        filtered_gainers_pool = render_custom_stock_filters(
            stock_df, key_prefix="tab3_gainers_filter"
        )
        if filtered_gainers_pool.empty:
            st.info("No custom stocks match the Top Gainers filters.")
        else:
            gm_col1, gm_col2 = st.columns([3, 2])
            with gm_col1:
                gainer_metric = st.selectbox(
                    "Rank Top Gainers By:",
                    options=rank_metric_choices,
                    index=0,
                    key="tab3_gainer_metric",
                )
            with gm_col2:
                max_g_rows = max(1, len(filtered_gainers_pool))
                top_g_n = st.slider(
                    "Top N Gainers:",
                    min_value=1,
                    max_value=min(50, max_g_rows),
                    value=min(10, max_g_rows),
                    step=1,
                    key="tab3_top_g_n",
                )

            base_g = filtered_gainers_pool[ordered_t3_cols]
            gainers_df = (
                base_g.assign(
                    _rank=pd.to_numeric(base_g[gainer_metric], errors="coerce").fillna(
                        float("-inf")
                    )
                )
                .sort_values(by="_rank", ascending=False, kind="mergesort")
                .drop(columns=["_rank"])
                .head(top_g_n)
                .reset_index(drop=True)
            )
            render_scanner_table(
                gainers_df,
                height=380,
                include_pct_cols=True,
                include_volume_cols=True,
                table_key="tab3_gainers_table",
            )

        st.divider()

        st.markdown("### Top Losers")
        filtered_losers_pool = render_custom_stock_filters(
            stock_df, key_prefix="tab3_losers_filter"
        )
        if filtered_losers_pool.empty:
            st.info("No custom stocks match the Top Losers filters.")
        else:
            lm_col1, lm_col2 = st.columns([3, 2])
            with lm_col1:
                loser_metric = st.selectbox(
                    "Rank Top Losers By:",
                    options=rank_metric_choices,
                    index=0,
                    key="tab3_loser_metric",
                )
            with lm_col2:
                max_l_rows = max(1, len(filtered_losers_pool))
                top_l_n = st.slider(
                    "Top N Losers:",
                    min_value=1,
                    max_value=min(50, max_l_rows),
                    value=min(10, max_l_rows),
                    step=1,
                    key="tab3_top_l_n",
                )

            base_l = filtered_losers_pool[ordered_t3_cols]
            losers_df = (
                base_l.assign(
                    _rank=pd.to_numeric(base_l[loser_metric], errors="coerce").fillna(float("inf"))
                )
                .sort_values(by="_rank", ascending=True, kind="mergesort")
                .drop(columns=["_rank"])
                .head(top_l_n)
                .reset_index(drop=True)
            )
            render_scanner_table(
                losers_df,
                height=380,
                include_pct_cols=True,
                include_volume_cols=True,
                table_key="tab3_losers_table",
            )
