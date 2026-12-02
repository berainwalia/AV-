import json
import os
import uuid
from datetime import datetime, time, timedelta
from io import StringIO
from urllib.parse import quote

import pandas as pd
import pytz
import streamlit as st
import yfinance as yf
from streamlit_autorefresh import st_autorefresh

# ---------------------------------------------------------
# 1. PAGE CONFIG & CONSTANTS
# ---------------------------------------------------------
st.set_page_config(
    page_title="Real-Time Sector & Stock Breakout Scanner",
    page_icon="📈",
    layout="wide",
)

IST = pytz.timezone("Asia/Kolkata")
DAILY_RESET_TIME = time(9, 10)  # 9:10 AM IST
CUSTOM_STOCKS_FILE = "custom_stocks.json"
MAX_CUSTOM_ENTRIES = 700
DEFAULT_MIN_TURNOVER_CR = 20.0  # ₹20 Crore minimum turnover
TRADINGCHARTS_TERMINAL_URL = "https://tradingcharts.co/terminal"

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

# Exact TradingCharts symbol IDs for sectors: "NSEI30:<NAME>"
SECTOR_TC_SYMBOLS = {
    "NIFTY 50": "NSEI2600:NIFTY 50",
    "NIFTY CEMENT": "NSEI30:NIFTY CEMENT",
    "NIFTY IT": "NSEI30:NIFTY IT",
    "NIFTY AUTO": "NSEI30:NIFTY AUTO",
    "NIFTY PHARMA": "NSEI30:NIFTY PHARMA",
    "NIFTY FMCG": "NSEI30:NIFTY FMCG",
    "NIFTY METAL": "NSEI30:NIFTY METAL",
    "NIFTY REALTY": "NSEI30:NIFTY REALTY",
    "NIFTY ENERGY": "NSEI30:NIFTY ENERGY",
    "NIFTY INFRA": "NSEI30:NIFTY INFRA",
    "NIFTY PSU BANK": "NSEI30:NIFTY PSU BANK",
    "NIFTY MEDIA": "NSEI30:NIFTY MEDIA",
    "NIFTY FIN SERVICE": "NSEI30:NIFTY FIN SERVICE",
    "NIFTY PVT BANK": "NSEI30:NIFTY PVT BANK",
    "NIFTY HEALTHCARE": "NSEI30:NIFTY HEALTHCARE",
    "NIFTY CONSUMER DUR": "NSEI30:NIFTY CONSUMER DUR",
    "NIFTY OIL & GAS": "NSEI30:NIFTY OIL & GAS",
    "NIFTY FINSEREXBNK": "NSEI30:NIFTY FINSEREXBNK",
    "NIFTY RAILWAYSPSU": "NSEI30:NIFTY RAILWAYSPSU",
    "NIFTY MS IT TELCM": "NSEI30:NIFTY MS IT TELCM",
    "NIFTY PSE": "NSEI30:NIFTY PSE",
    "NIFTY SERVICES": "NSEI30:NIFTY SERVICES",
    "NIFTY CPSE": "NSEI30:NIFTY CPSE",
    "NIFTY INDIA DEFENCE": "NSEI30:NIFTY INDIA DEFENCE",
    "NIFTY INDIA MFG": "NSEI30:NIFTY INDIA MFG",
    "NIFTY CAPITAL MKT": "NSEI30:NIFTY CAPITAL MKT",
    "NIFTY CHEMICALS": "NSEI30:NIFTY CHEMICALS",
    "NIFTY HOUSING": "NSEI30:NIFTY HOUSING",
    "NIFTY TRANS & LOG": "NSEI30:NIFTY TRANS & LOG",
}

# Exact TradingCharts exchange-code prefixes for stocks: "NSEE<CODE>"
STOCK_TC_PREFIXES = {
    "IPCALAB": "NSEE1633",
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


def build_tradingcharts_url(ticker: str, label: str = "", is_sector: bool = False) -> str:
    clean_ticker = str(ticker).strip().upper()
    clean_label = str(label).strip().upper()

    if is_sector:
        tc_sym = SECTOR_TC_SYMBOLS.get(clean_label) or SECTOR_TC_SYMBOLS.get(clean_ticker)
        if not tc_sym:
            sector_name = clean_label if clean_label else clean_ticker.lstrip("^")
            tc_sym = f"NSEI30:{sector_name}"
        return f"{TRADINGCHARTS_TERMINAL_URL}?symbol={quote(tc_sym, safe='')}"

    if clean_ticker.endswith(".NS") or clean_ticker.endswith(".BO"):
        base_sym = clean_ticker[:-3]
    else:
        base_sym = clean_ticker.lstrip("^")

    prefix = STOCK_TC_PREFIXES.get(base_sym)
    tc_stock_sym = f"{prefix}:{base_sym}" if prefix else f"NSE:{base_sym}"
    return f"{TRADINGCHARTS_TERMINAL_URL}?symbol={quote(tc_stock_sym, safe='')}"


def load_custom_stocks():
    if os.path.exists(CUSTOM_STOCKS_FILE):
        try:
            with open(CUSTOM_STOCKS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    cleaned = []
                    for item in data[:MAX_CUSTOM_ENTRIES]:
                        if isinstance(item, dict) and item.get("symbol"):
                            cleaned.append({
                                "id": str(item.get("id") or uuid.uuid4())[:8],
                                "symbol": normalize_ticker(item["symbol"]),
                                "sector": str(item.get("sector") or "Uncategorized").strip() or "Uncategorized",
                            })
                    return cleaned
        except Exception:
            pass
    return [item.copy() for item in DEFAULT_CUSTOM_STOCKS]


def save_custom_stocks(entries):
    with open(CUSTOM_STOCKS_FILE, "w", encoding="utf-8") as f:
        json.dump(entries[:MAX_CUSTOM_ENTRIES], f, indent=2)


# ---------------------------------------------------------
# 2. DAILY 9:10 AM IST AUTO-RESET ENGINE
# ---------------------------------------------------------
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

# ---------------------------------------------------------
# 3. SIDEBAR: REFRESH, MANUAL RESET & SECTOR CONTROLS
# ---------------------------------------------------------
with st.sidebar:
    st.header("⚙️ Dashboard Controls")

    if st.button("🔄 Refresh Market Data Now", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    auto_refresh = st.toggle("Live Auto-Refresh", value=True)
    refresh_interval = st.slider("Refresh Interval (seconds)", min_value=30, max_value=300, value=60, step=15)
    if auto_refresh:
        st_autorefresh(interval=refresh_interval * 1000, key="datarefresh")

    st.info("🕘 **Daily Auto-Reset:** Enabled for **9:10 AM IST** (custom stock list is kept).")
    if st.session_state.get("last_auto_reset_ts"):
        st.caption(f"Last 9:10 AM reset ran: {st.session_state.last_auto_reset_ts}")

    st.divider()
    st.subheader("➕ Add Sector (Tab 1)")
    new_name = st.text_input("Sector Display Name", placeholder="e.g., NIFTY BANK")
    new_ticker = st.text_input("Yahoo Ticker", placeholder="e.g., ^NSEBANK")
    if st.button("Add Sector", use_container_width=True):
        if new_name and new_ticker:
            st.session_state.sectors[new_name.strip()] = new_ticker.strip()
            st.success(f"Added {new_name.strip()}")
            st.rerun()

    st.divider()
    st.subheader("🗑️ Remove / Reset Sectors (Tab 1)")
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


# ---------------------------------------------------------
# 4. MARKET METRICS ENGINE (SHARED BY SECTORS & STOCKS)
# ---------------------------------------------------------
def _extract_1d_series(df: pd.DataFrame, col_name: str, default_val: float = 0.0) -> pd.Series:
    if col_name not in df.columns:
        return pd.Series(default_val, index=df.index, dtype="float64")
    col = df[col_name]
    if isinstance(col, pd.DataFrame):
        col = col.iloc[:, 0]
    return pd.to_numeric(col, errors="coerce")


def _normalize_ohlcv_df(raw_df: pd.DataFrame) -> pd.DataFrame:
    if raw_df is None or raw_df.empty:
        return pd.DataFrame()
    df = raw_df.copy()
    if isinstance(df.columns, pd.MultiIndex):
        # Flatten if needed while preserving OHLCV field names
        level_0 = set(df.columns.get_level_values(0))
        level_1 = set(df.columns.get_level_values(1))
        ohlcv_names = {"Open", "High", "Low", "Close", "Adj Close", "Volume"}
        if level_0 & ohlcv_names:
            df.columns = df.columns.get_level_values(0)
        elif level_1 & ohlcv_names:
            df.columns = df.columns.get_level_values(1)

    normalized = pd.DataFrame(index=df.index)
    for field in ["Open", "High", "Low", "Close", "Volume"]:
        normalized[field] = _extract_1d_series(df, field, default_val=0.0)
    normalized = normalized.dropna(subset=["High", "Low", "Close"], how="all")
    return normalized


def compute_metrics_for_ticker(raw_df: pd.DataFrame):
    df = _normalize_ohlcv_df(raw_df)
    if df.empty or len(df) < 5:
        return None

    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC").tz_convert(IST)
    else:
        df.index = df.index.tz_convert(IST)

    df = df.sort_index()
    df["Date"] = df.index.date
    unique_dates = sorted(df["Date"].unique())
    if len(unique_dates) < 2:
        return None

    today_date = unique_dates[-1]
    prev_date = unique_dates[-2]

    today_df = df[df["Date"] == today_date].dropna(subset=["Close"])
    prev_df = df[df["Date"] == prev_date].dropna(subset=["High", "Low", "Close"])

    if today_df.empty or prev_df.empty:
        return None

    ltp = float(today_df["Close"].iloc[-1])
    prev_close = float(prev_df["Close"].iloc[-1])

    pdh = float(prev_df["High"].max())
    pdl = float(prev_df["Low"].min())

    # First 15 minutes of NSE session: 09:15 to 09:29 IST (9:15, 9:20, 9:25 5m candles)
    orb_df = today_df.between_time(time(9, 15), time(9, 29), inclusive="both")
    orb_ready = len(orb_df) >= 3 or today_df.index[-1].time() >= time(9, 30)

    if not orb_df.empty:
        orb_high = float(orb_df["High"].max())
        orb_low = float(orb_df["Low"].min())
    else:
        orb_high = float(today_df["High"].iloc[0])
        orb_low = float(today_df["Low"].iloc[0])

    above_pdh = ltp > pdh
    below_pdl = ltp < pdl
    above_orb = orb_ready and (ltp > orb_high)
    below_orb = orb_ready and (ltp < orb_low)

    # Strong Bull: crosses above BOTH 15m High today AND Previous Day High (PDH)
    # Strong Bear: crosses below BOTH 15m Low today AND Previous Day Low (PDL)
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

    vol_series = df["Volume"].fillna(0.0)
    today_vol_series = today_df["Volume"].fillna(0.0)
    prev_vol_series = prev_df["Volume"].fillna(0.0)

    daily_vol = float(today_vol_series.sum())
    prev_daily_vol = float(prev_vol_series.sum())
    daily_vol_pct = round(((daily_vol - prev_daily_vol) / prev_daily_vol) * 100, 2) if prev_daily_vol > 0 else 0.0

    # Rupee value of daily traded volume in Crores (1 Crore = 1,00,00,000)
    turnover_cr = round((ltp * daily_vol) / 1e7, 2)

    def window_vol_and_pct(bars_count: int):
        if len(vol_series) >= bars_count:
            curr_vol = float(vol_series.iloc[-bars_count:].sum())
        else:
            curr_vol = float(vol_series.sum())

        if len(vol_series) >= bars_count * 2:
            prev_window_vol = float(vol_series.iloc[-(bars_count * 2):-bars_count].sum())
        else:
            prev_window_vol = 0.0

        vol_pct = round(((curr_vol - prev_window_vol) / prev_window_vol) * 100, 2) if prev_window_vol > 0 else 0.0
        return int(round(curr_vol)), vol_pct

    vol_5m, vol_5m_pct = window_vol_and_pct(1)
    vol_10m, vol_10m_pct = window_vol_and_pct(2)
    vol_15m, vol_15m_pct = window_vol_and_pct(3)
    vol_1h, vol_1h_pct = window_vol_and_pct(12)
    vol_4h, vol_4h_pct = window_vol_and_pct(48)

    return {
        "LTP": round(ltp, 2),
        "Turnover (₹ Cr)": turnover_cr,
        "Signal": signal,
        "PDH Status": "Above PDH" if above_pdh else ("Below PDL" if below_pdl else "Inside"),
        "15m ORB Status": "Above 15m H" if above_orb else ("Below 15m L" if below_orb else "Inside"),
        "Daily %": round(((ltp - prev_close) / prev_close) * 100, 2) if prev_close else 0.0,
        "5m %": round(pct_change_bars(1), 2),
        "10m %": round(pct_change_bars(2), 2),
        "15m %": round(pct_change_bars(3), 2),
        "30m %": round(pct_change_bars(6), 2),
        "1h %": round(pct_change_bars(12), 2),
        "4h %": round(pct_change_bars(48), 2),
        "Daily Vol": int(round(daily_vol)),
        "5m Vol": vol_5m,
        "10m Vol": vol_10m,
        "15m Vol": vol_15m,
        "1h Vol": vol_1h,
        "4h Vol": vol_4h,
        "Daily Vol %": daily_vol_pct,
        "5m Vol %": vol_5m_pct,
        "10m Vol %": vol_10m_pct,
        "15m Vol %": vol_15m_pct,
        "1h Vol %": vol_1h_pct,
        "4h Vol %": vol_4h_pct,
        "PDH": round(pdh, 2),
        "PDL": round(pdl, 2),
        "15m High": round(orb_high, 2),
        "15m Low": round(orb_low, 2),
    }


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

    if raw_5m is None or raw_5m.empty:
        return {}

    metrics_map = {}
    for ticker in tickers:
        try:
            if len(tickers) == 1:
                df = raw_5m
            else:
                if isinstance(raw_5m.columns, pd.MultiIndex):
                    if ticker in raw_5m.columns.get_level_values(0):
                        df = raw_5m[ticker]
                    elif ticker in raw_5m.columns.get_level_values(-1):
                        df = raw_5m.xs(ticker, level=-1, axis=1)
                    else:
                        continue
                else:
                    df = raw_5m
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
            sector_metrics = {
                k: v for k, v in m.items()
                if not k.endswith("Vol") and not k.endswith("Vol %") and k != "Turnover (₹ Cr)"
            }
            rows.append({
                "Sector": name,
                "TC Chart": build_tradingcharts_url(ticker, label=name, is_sector=True),
                "Ticker": ticker,
                **sector_metrics,
            })
    return pd.DataFrame(rows)


def build_custom_stocks_df(entries: list, metrics_map: dict) -> pd.DataFrame:
    rows = []
    for item in entries:
        sym = item["symbol"]
        sec = item["sector"]
        m = metrics_map.get(sym)
        if m:
            rows.append({
                "Entry ID": item["id"],
                "Stock": sym,
                "TC Chart": build_tradingcharts_url(sym, label=sym, is_sector=False),
                "Sector": sec,
                **m,
            })
    return pd.DataFrame(rows)


def build_high_turnover_df(entries: list, metrics_map: dict, min_turnover_cr: float) -> pd.DataFrame:
    seen_symbols = set()
    rows = []
    for item in entries:
        sym = item["symbol"]
        if sym in seen_symbols:
            continue
        m = metrics_map.get(sym)
        if m and m.get("Turnover (₹ Cr)", 0.0) >= min_turnover_cr:
            seen_symbols.add(sym)
            rows.append({
                "Stock": sym,
                "TC Chart": build_tradingcharts_url(sym, label=sym, is_sector=False),
                "Sector": item["sector"],
                **m,
            })
    return pd.DataFrame(rows)


# ---------------------------------------------------------
# 5. STYLING & TABLE RENDER HELPER (GREEN > 0, RED < 0)
# ---------------------------------------------------------
PCT_COLS = [
    "Daily %", "5m %", "10m %", "15m %", "30m %", "1h %", "4h %",
    "Daily Vol %", "5m Vol %", "10m Vol %", "15m Vol %", "1h Vol %", "4h Vol %",
]
PRICE_COLS = ["LTP", "PDH", "PDL", "15m High", "15m Low"]
VOL_COLS = ["Daily Vol", "5m Vol", "10m Vol", "15m Vol", "1h Vol", "4h Vol"]
TURNOVER_COLS = ["Turnover (₹ Cr)"]


def highlight_pos_neg(val):
    if isinstance(val, (int, float)):
        if val > 0:
            return "color: #00c853; font-weight: 600;"
        elif val < 0:
            return "color: #ff1744; font-weight: 600;"
    return ""


def highlight_turnover(val):
    if isinstance(val, (int, float)) and val >= DEFAULT_MIN_TURNOVER_CR:
        return "color: #00e676; font-weight: 700;"
    return ""


def highlight_signal(val):
    s = str(val)
    if "STRONG BULL" in s:
        return "background-color: rgba(0, 200, 83, 0.25); color: #00e676; font-weight: bold;"
    elif "STRONG BEAR" in s:
        return "background-color: rgba(255, 23, 68, 0.25); color: #ff5252; font-weight: bold;"
    elif "Crossed PDH" in s or "Crossed 15m High" in s:
        return "background-color: rgba(0, 200, 83, 0.12); color: #69f0ae;"
    elif "Crossed PDL" in s or "Crossed 15m Low" in s:
        return "background-color: rgba(255, 23, 68, 0.12); color: #ff8a80;"
    return "color: #9e9e9e;"


def render_scanner_table(df: pd.DataFrame, height: int = 600):
    present_price_cols = [c for c in PRICE_COLS if c in df.columns]
    present_vol_cols = [c for c in VOL_COLS if c in df.columns]
    present_pct_cols = [c for c in PCT_COLS if c in df.columns]
    present_turnover_cols = [c for c in TURNOVER_COLS if c in df.columns]
    numeric_highlight_cols = present_price_cols + present_vol_cols + present_pct_cols

    format_dict = {}
    for c in present_price_cols:
        format_dict[c] = "{:,.2f}"
    for c in present_vol_cols:
        format_dict[c] = "{:,}"
    for c in present_pct_cols:
        format_dict[c] = "{:+.2f}%"
    for c in present_turnover_cols:
        format_dict[c] = "₹{:,.2f} Cr"

    styled = df.style
    if numeric_highlight_cols:
        styled = styled.map(highlight_pos_neg, subset=numeric_highlight_cols)
    if present_turnover_cols:
        styled = styled.map(highlight_turnover, subset=present_turnover_cols)
    if "Signal" in df.columns:
        styled = styled.map(highlight_signal, subset=["Signal"])
    if format_dict:
        styled = styled.format(format_dict)

    column_config = {
        "TC Chart": st.column_config.LinkColumn(
            label="TradingCharts",
            display_text="Open Chart ↗",
        ),
    }

    st.dataframe(
        styled,
        column_config=column_config,
        use_container_width=True,
        height=height,
        hide_index=True,
    )


def apply_signal_filter(df: pd.DataFrame, filter_choice: str) -> pd.DataFrame:
    if filter_choice == "All Signals":
        return df
    if filter_choice in SIGNAL_OPTIONS:
        return df[df["Signal"] == filter_choice]
    return df


# ---------------------------------------------------------
# 6. HEADER & SINGLE BATCH FETCH ACROSS ALL TABS
# ---------------------------------------------------------
st.title("📊 Real-Time Sector & Stock Breakout Dashboard")
st.caption(
    f"Sectors: **{len(st.session_state.sectors)}** | "
    f"Custom Stock Entries: **{len(st.session_state.custom_stocks)}/{MAX_CUSTOM_ENTRIES}** | "
    f"Auto-Reset: **9:10 AM IST** | "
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

tab1, tab2, tab3 = st.tabs([
    "🌐 Tab 1: Sector Breakout Scanner",
    f"🎯 Tab 2: Custom Stock Scanner ({len(st.session_state.custom_stocks)}/{MAX_CUSTOM_ENTRIES})",
    "💰 Tab 3: ₹20 Cr+ Volume Stocks",
])

# ---------------------------------------------------------
# 7. TAB 1: SECTOR BREAKOUT SCANNER
# ---------------------------------------------------------
with tab1:
    sector_df = build_sectors_df(st.session_state.sectors, metrics_map)

    if sector_df.empty:
        st.warning("No sector data available right now. Check ticker symbols or market hours.")
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("🚀 Dual Bullish (PDH + 15m H)", int(sector_df["Signal"].str.contains("STRONG BULL").sum()))
        c2.metric("🔻 Dual Bearish (PDL + 15m L)", int(sector_df["Signal"].str.contains("STRONG BEAR").sum()))
        c3.metric("🟢 Above Prev Day High", int((sector_df["PDH Status"] == "Above PDH").sum()))
        c4.metric("🔴 Below Prev Day Low", int((sector_df["PDH Status"] == "Below PDL").sum()))

        t1_filter = st.radio(
            "Filter Sectors by Signal:",
            ["All Signals"] + SIGNAL_OPTIONS,
            horizontal=True,
            key="tab1_filter",
        )

        view_t1 = apply_signal_filter(sector_df, t1_filter).sort_values(by="Daily %", ascending=False).reset_index(drop=True)
        render_scanner_table(view_t1)

# ---------------------------------------------------------
# 8. TAB 2: CUSTOM STOCK SCANNER (UP TO 700 ENTRIES)
# ---------------------------------------------------------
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
        add_clicked = st.button("➕ Add Stock", use_container_width=True, key="btn_add_custom")

    if add_clicked:
        norm_sym = normalize_ticker(inp_stock)
        clean_sec = inp_sector.strip() if inp_sector.strip() else "Uncategorized"
        if not norm_sym:
            st.error("Please enter a valid stock symbol.")
        elif len(st.session_state.custom_stocks) >= MAX_CUSTOM_ENTRIES:
            st.error(f"Limit reached ({MAX_CUSTOM_ENTRIES} entries). Remove entries before adding more.")
        else:
            st.session_state.custom_stocks.append({
                "id": str(uuid.uuid4())[:8],
                "symbol": norm_sym,
                "sector": clean_sec,
            })
            save_custom_stocks(st.session_state.custom_stocks)
            st.success(f"Added **{norm_sym}** under sector **{clean_sec}**.")
            st.rerun()

    r_col1, r_col2, r_col3 = st.columns([1.5, 1.5, 3])
    with r_col1:
        if st.button("↩️ Reset to Default List", use_container_width=True, key="btn_reset_default_stocks"):
            st.session_state.custom_stocks = [item.copy() for item in DEFAULT_CUSTOM_STOCKS]
            save_custom_stocks(st.session_state.custom_stocks)
            st.success("Reset custom stock list to defaults.")
            st.rerun()
    with r_col2:
        if st.button("🧹 Clear All Custom Stocks", use_container_width=True, key="btn_clear_all_stocks"):
            st.session_state.custom_stocks = []
            save_custom_stocks(st.session_state.custom_stocks)
            st.warning("Cleared all custom stock entries.")
            st.rerun()

    with st.expander("📥 Bulk Add Stocks (Paste `STOCK, SECTOR` One Per Line — Up to 700 Total)"):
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
                    st.session_state.custom_stocks.append({
                        "id": str(uuid.uuid4())[:8],
                        "symbol": sym,
                        "sector": sec,
                    })
                    added_count += 1
            save_custom_stocks(st.session_state.custom_stocks)
            st.success(f"Imported {added_count} stock-sector rows.")
            st.rerun()

    with st.expander("💾 Export & Import Custom Stock List (CSV / JSON)"):
        ex_col1, ex_col2 = st.columns(2)

        export_df = pd.DataFrame(st.session_state.custom_stocks)
        if export_df.empty:
            export_df = pd.DataFrame(columns=["id", "symbol", "sector"])

        with ex_col1:
            csv_data = export_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="⬇️ Export List as CSV",
                data=csv_data,
                file_name="custom_stocks_700.csv",
                mime="text/csv",
                use_container_width=True,
                key="btn_export_csv",
            )

        with ex_col2:
            json_data = json.dumps(st.session_state.custom_stocks, indent=2).encode("utf-8")
            st.download_button(
                label="⬇️ Export List as JSON",
                data=json_data,
                file_name="custom_stocks_700.json",
                mime="application/json",
                use_container_width=True,
                key="btn_export_json",
            )

        st.divider()
        import_mode = st.radio(
            "When importing a file:",
            ["Append to existing list (up to 700)", "Replace existing list"],
            horizontal=True,
            key="import_mode_radio",
        )
        uploaded_file = st.file_uploader(
            "Upload CSV or JSON file (CSV needs `symbol` and `sector` columns)",
            type=["csv", "json"],
            key="custom_stocks_uploader",
        )

        if uploaded_file is not None and st.button("📤 Import Uploaded File", key="btn_import_file"):
            imported_rows = []
            try:
                if uploaded_file.name.lower().endswith(".json"):
                    raw_json = json.load(uploaded_file)
                    if isinstance(raw_json, list):
                        for item in raw_json:
                            if isinstance(item, dict) and item.get("symbol"):
                                sym = normalize_ticker(item["symbol"])
                                sec = str(item.get("sector") or "Uncategorized").strip() or "Uncategorized"
                                if sym:
                                    imported_rows.append({
                                        "id": str(uuid.uuid4())[:8],
                                        "symbol": sym,
                                        "sector": sec,
                                    })
                elif uploaded_file.name.lower().endswith(".csv"):
                    content = uploaded_file.getvalue().decode("utf-8")
                    imp_df = pd.read_csv(StringIO(content))
                    cols_lower = {c.lower().strip(): c for c in imp_df.columns}
                    sym_col = cols_lower.get("symbol") or cols_lower.get("stock") or cols_lower.get("ticker")
                    sec_col = cols_lower.get("sector")
                    if not sym_col:
                        st.error("CSV must contain a 'symbol', 'stock', or 'ticker' column.")
                    else:
                        for _, row in imp_df.iterrows():
                            sym = normalize_ticker(row[sym_col])
                            sec = str(row[sec_col]).strip() if sec_col and pd.notna(row[sec_col]) and str(row[sec_col]).strip() else "Uncategorized"
                            if sym:
                                imported_rows.append({
                                    "id": str(uuid.uuid4())[:8],
                                    "symbol": sym,
                                    "sector": sec,
                                })

                if imported_rows:
                    if import_mode.startswith("Replace"):
                        updated = imported_rows[:MAX_CUSTOM_ENTRIES]
                    else:
                        remaining_slots = max(0, MAX_CUSTOM_ENTRIES - len(st.session_state.custom_stocks))
                        updated = st.session_state.custom_stocks + imported_rows[:remaining_slots]

                    st.session_state.custom_stocks = updated
                    save_custom_stocks(st.session_state.custom_stocks)
                    st.success(f"Imported {len(imported_rows)} rows. Total entries: {len(st.session_state.custom_stocks)}/{MAX_CUSTOM_ENTRIES}.")
                    st.rerun()
            except Exception as e:
                st.error(f"Could not import file: {e}")

    st.divider()

    stock_df = build_custom_stocks_df(st.session_state.custom_stocks, metrics_map)

    if stock_df.empty:
        st.info("No custom stock data displayed yet. Add stocks above or import a CSV/JSON file.")
    else:
        sc1, sc2, sc3, sc4 = st.columns(4)
        sc1.metric("🚀 Dual Bullish", int(stock_df["Signal"].str.contains("STRONG BULL").sum()))
        sc2.metric("🔻 Dual Bearish", int(stock_df["Signal"].str.contains("STRONG BEAR").sum()))
        sc3.metric("🟢 Above PDH", int((stock_df["PDH Status"] == "Above PDH").sum()))
        sc4.metric("🔴 Below PDL", int((stock_df["PDH Status"] == "Below PDL").sum()))

        f_col1, f_col2, f_col3 = st.columns([2, 2, 2])
        with f_col1:
            available_sectors = sorted(stock_df["Sector"].unique().tolist())
            selected_sec_filters = st.multiselect(
                "Filter by Sector (select one or more; empty = all):",
                available_sectors,
                default=[],
                key="tab2_sec_filter",
            )
        with f_col2:
            present_signals = [opt for opt in SIGNAL_OPTIONS if opt in stock_df["Signal"].unique()]
            signal_filter_choices = ["All Signals"] + present_signals
            selected_sig_filter = st.selectbox(
                "Filter by Breakout / Signal:",
                signal_filter_choices,
                key="tab2_sig_filter",
            )
        with f_col3:
            search_stock = st.text_input("Search Stock Symbol:", placeholder="e.g., RELIANCE", key="tab2_search")

        view_t2 = stock_df.copy()
        if selected_sec_filters:
            view_t2 = view_t2[view_t2["Sector"].isin(selected_sec_filters)]
        if selected_sig_filter != "All Signals":
            view_t2 = view_t2[view_t2["Signal"] == selected_sig_filter]
        if search_stock.strip():
            q = search_stock.strip().upper()
            view_t2 = view_t2[view_t2["Stock"].str.upper().str.contains(q, na=False)]

        view_t2 = view_t2.sort_values(by="Daily %", ascending=False).reset_index(drop=True)
        render_scanner_table(view_t2.drop(columns=["Entry ID"]), height=550)

        with st.expander("🗑️ Remove Specific Stock-Sector Entries"):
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

# ---------------------------------------------------------
# 9. TAB 3: ₹20 CR+ DAILY VOLUME (LTP * DAILY VOL) SCANNER
# ---------------------------------------------------------
with tab3:
    st.subheader("💰 High Rupee Turnover Stocks (`LTP × Daily Volume`)")

    t3_ctrl1, t3_ctrl2, t3_ctrl3 = st.columns([2, 2, 2])
    with t3_ctrl1:
        min_turnover_cr = st.slider(
            "Minimum Daily Turnover (₹ Crores):",
            min_value=1.0,
            max_value=500.0,
            value=DEFAULT_MIN_TURNOVER_CR,
            step=5.0,
            key="tab3_min_turnover",
        )
    with t3_ctrl2:
        t3_sig_filter = st.selectbox(
            "Filter by Breakout / Signal:",
            ["All Signals"] + SIGNAL_OPTIONS,
            key="tab3_sig_filter",
        )
    with t3_ctrl3:
        t3_search = st.text_input(
            "Search Stock Symbol:",
            placeholder="e.g., RELIANCE or TCS",
            key="tab3_search",
        )

    turnover_df = build_high_turnover_df(
        st.session_state.custom_stocks,
        metrics_map,
        min_turnover_cr=min_turnover_cr,
    )

    if turnover_df.empty:
        st.info(
            f"No stocks currently meet **₹{min_turnover_cr:,.2f} Cr+** daily turnover "
            f"(`LTP × Daily Vol`). Add more stocks in Tab 2 or lower the threshold slider."
        )
    else:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric(f"Qualifying Stocks (≥ ₹{min_turnover_cr:g} Cr)", len(turnover_df))
        m2.metric("Highest Turnover", f"₹{turnover_df['Turnover (₹ Cr)'].max():,.2f} Cr")
        m3.metric("🚀 Dual Bullish", int(turnover_df["Signal"].str.contains("STRONG BULL").sum()))
        m4.metric("🔻 Dual Bearish", int(turnover_df["Signal"].str.contains("STRONG BEAR").sum()))

        view_t3 = apply_signal_filter(turnover_df, t3_sig_filter)
        if t3_search.strip():
            q3 = t3_search.strip().upper()
            view_t3 = view_t3[view_t3["Stock"].str.upper().str.contains(q3, na=False)]

        view_t3 = view_t3.sort_values(by="Turnover (₹ Cr)", ascending=False).reset_index(drop=True)
        render_scanner_table(view_t3, height=550)
