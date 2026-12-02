import streamlit as st
import yfinance as yf
import pandas as pd
from datetime import datetime, time
import pytz
from streamlit_autorefresh import st_autorefresh

# ---------------------------------------------------------
# 1. PAGE CONFIG & AUTO-REFRESH
# ---------------------------------------------------------
st.set_page_config(
    page_title="Real-Time Sector Breakout Scanner",
    page_icon="📈",
    layout="wide"
)

IST = pytz.timezone("Asia/Kolkata")

# Default 40+ Indian Market Sectoral & Thematic Indices on Yahoo Finance
DEFAULT_SECTORS = {
    "NIFTY 50": "^NSEI",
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
    "NIFTY CONSUMPTION": "^CNXCONSUM",
    "NIFTY SERVICES": "^CNXSERVICE",
    "NIFTY CPSE": "CPSE.NS",
    "NIFTY INDIA DEFENCE": "MODEFENCE.NS",
    "NIFTY INDIA DIGITAL": "NIFTY_IND_DIGITAL.NS",
    "NIFTY INDIA MFG": "NIFTY_INDIA_MFG.NS",
    "NIFTY TOURISM": "NIFTY_TOURISM.NS",
    "NIFTY CAPITAL MKT": "NIFTY_CAPITAL_MKT.NS",
    "NIFTY CHEMICALS": "NIFTY_CHEMICALS.NS",
    "NIFTY HOUSING": "NIFTY_HOUSING.NS",
    "NIFTY TRANS & LOG": "NIFTY_TRANS_LOGIS.NS",
    "NIFTY CEMENT": "NIFTY_CEMENT.NS",
    "NIFTY CHEMICALS": "NIFTY_CHEMICALS.NS",
    "NIFTY FINSEREXBNK": "NIFTY_FINSEREXBNK.NS",
    "NIFTY RAILWAYSPSU": "NIFTY_RAILWAYSPSU.NS",

}

if "sectors" not in st.session_state:
    st.session_state.sectors = DEFAULT_SECTORS.copy()

# ---------------------------------------------------------
# 2. SIDEBAR: CUSTOMIZE SECTORS & REFRESH SETTINGS
# ---------------------------------------------------------
with st.sidebar:
    st.header("⚙️ Dashboard Controls")
    
    auto_refresh = st.toggle("Live Auto-Refresh (60s)", value=True)
    if auto_refresh:
        st_autorefresh(interval=60 * 1000, key="datarefresh")
        
    st.divider()
    st.subheader("➕ Add Custom Sector / Ticker")
    new_name = st.text_input("Display Name (e.g., NIFTY BANK)")
    new_ticker = st.text_input("Yahoo Ticker (e.g., ^NSEBANK)")
    if st.button("Add Sector", use_container_width=True):
        if new_name and new_ticker:
            st.session_state.sectors[new_name.upper().strip()] = new_ticker.strip()
            st.success(f"Added {new_name.upper()}")
            st.rerun()

    st.divider()
    st.subheader("🗑️ Remove Sectors")
    to_remove = st.multiselect(
        "Select sectors to remove:",
        options=list(st.session_state.sectors.keys())
    )
    if st.button("Remove Selected", use_container_width=True):
        for item in to_remove:
            del st.session_state.sectors[item]
        st.rerun()
        
    if st.button("Reset to Default 40 Sectors", use_container_width=True):
        st.session_state.sectors = DEFAULT_SECTORS.copy()
        st.rerun()

# ---------------------------------------------------------
# 3. DATA FETCHING & CALCULATION ENGINE
# ---------------------------------------------------------
@st.cache_data(ttl=55)
def fetch_sector_data(sector_dict):
    tickers = list(sector_dict.values())
    if not tickers:
        return pd.DataFrame()

    # Batch download 5 days of 5-minute intraday data (covers PDH/PDL, ORB, and all timeframes)
    raw_5m = yf.download(
        tickers=tickers,
        period="5d",
        interval="5m",
        group_by="ticker",
        progress=False,
        threads=True
    )

    results = []
    
    for name, ticker in sector_dict.items():
        try:
            df = raw_5m[ticker].dropna(how="all") if len(tickers) > 1 else raw_5m.dropna(how="all")
            if df.empty or len(df) < 5:
                continue

            # Ensure timezone is IST
            if df.index.tz is None:
                df.index = df.index.tz_localize("UTC").tz_convert(IST)
            else:
                df.index = df.index.tz_convert(IST)

            # Separate trading dates
            df["Date"] = df.index.date
            unique_dates = sorted(df["Date"].unique())
            if len(unique_dates) < 2:
                continue

            today_date = unique_dates[-1]
            prev_date = unique_dates[-2]

            today_df = df[df["Date"] == today_date]
            prev_df = df[df["Date"] == prev_date]

            # Current Price & Previous Close
            ltp = float(today_df["Close"].iloc[-1])
            prev_close = float(prev_df["Close"].iloc[-1])

            # Previous Day High & Low (PDH / PDL)
            pdh = float(prev_df["High"].max())
            pdl = float(prev_df["Low"].min())

            # First 15-Minute High & Low (09:15 to 09:29 candles on 5m chart = 09:15, 09:20, 09:25)
            orb_df = today_df.between_time(time(9, 15), time(9, 29))
            if not orb_df.empty:
                orb_high = float(orb_df["High"].max())
                orb_low = float(orb_df["Low"].min())
            else:
                orb_high = float(today_df["High"].iloc[0])
                orb_low = float(today_df["Low"].iloc[0])

            # Breakout / Breakdown Flags
            above_pdh = ltp > pdh
            below_pdl = ltp < pdl
            above_orb = ltp > orb_high
            below_orb = ltp < orb_low

            # Signal Classification
            if above_pdh and above_orb:
                signal = "🚀 STRONG BULL (PDH + 15m)"
            elif below_pdl and below_orb:
                signal = "🔻 STRONG BEAR (PDL + 15m)"
            elif above_pdh:
                signal = "🟢 Crossed PDH"
            elif below_pdl:
                signal = "🔴 Crossed PDL"
            elif above_orb:
                signal = "🟩 Crossed 15m High"
            elif below_orb:
                signal = "🟥 Crossed 15m Low"
            else:
                signal = "⚪ Inside Range"

            # Helper for Multi-Timeframe % Change (based on 5-min bars)
            def pct_change_bars(bars_back):
                if len(df) > bars_back:
                    past_price = float(df["Close"].iloc[-(bars_back + 1)])
                    return ((ltp - past_price) / past_price) * 100
                return 0.0

            chg_daily = ((ltp - prev_close) / prev_close) * 100
            chg_5m = pct_change_bars(1)    # 1 x 5m = 5m
            chg_10m = pct_change_bars(2)   # 2 x 5m = 10m
            chg_15m = pct_change_bars(3)   # 3 x 5m = 15m
            chg_30m = pct_change_bars(6)   # 6 x 5m = 30m
            chg_1h = pct_change_bars(12)   # 12 x 5m = 60m
            chg_4h = pct_change_bars(48)   # 48 x 5m = 240m

            results.append({
                "Sector": name,
                "Ticker": ticker,
                "LTP": round(ltp, 2),
                "Signal": signal,
                "PDH Status": "Above PDH" if above_pdh else ("Below PDL" if below_pdl else "Inside"),
                "15m ORB Status": "Above 15m H" if above_orb else ("Below 15m L" if below_orb else "Inside"),
                "Daily %": round(chg_daily, 2),
                "5m %": round(chg_5m, 2),
                "10m %": round(chg_10m, 2),
                "15m %": round(chg_15m, 2),
                "30m %": round(chg_30m, 2),
                "1h %": round(chg_1h, 2),
                "4h %": round(chg_4h, 2),
                "PDH": round(pdh, 2),
                "PDL": round(pdl, 2),
                "15m High": round(orb_high, 2),
                "15m Low": round(orb_low, 2),
            })
        except Exception:
            continue

    return pd.DataFrame(results)

# ---------------------------------------------------------
# 4. DASHBOARD UI & STYLING
# ---------------------------------------------------------
st.title("📊 Real-Time Sector Breakout & Multi-Timeframe Dashboard")
st.caption(f"Tracking **{len(st.session_state.sectors)} Sectors** | Last Updated: **{datetime.now(IST).strftime('%d %b %Y, %I:%M:%S %p IST')}**")

with st.spinner("Fetching live Yahoo Finance data across all sectors..."):
    data_df = fetch_sector_data(st.session_state.sectors)

if data_df.empty:
    st.warning("No data returned. Check your internet connection or verify ticker symbols in the sidebar.")
    st.stop()

# Top Summary KPI Cards
col1, col2, col3, col4 = st.columns(4)
bull_both = len(data_df[data_df["Signal"].str.contains("STRONG BULL")])
bear_both = len(data_df[data_df["Signal"].str.contains("STRONG BEAR")])
pdh_cross = len(data_df[data_df["PDH Status"] == "Above PDH"])
pdl_cross = len(data_df[data_df["PDH Status"] == "Below PDL"])

col1.metric("🚀 Dual Bullish (PDH + 15m H)", bull_both)
col2.metric("🔻 Dual Bearish (PDL + 15m L)", bear_both)
col3.metric("🟢 Above Prev Day High", pdh_cross)
col4.metric("🔴 Below Prev Day Low", pdl_cross)

st.divider()

# Quick Filter Buttons
filter_option = st.radio(
    "Filter View:",
    ["All Sectors", "Only Breakouts (Bullish)", "Only Breakdowns (Bearish)", "Dual Breakouts/Breakdowns Only"],
    horizontal=True
)

filtered_df = data_df.copy()
if filter_option == "Only Breakouts (Bullish)":
    filtered_df = filtered_df[filtered_df["Signal"].str.contains("BULL|PDH|15m High")]
elif filter_option == "Only Breakdowns (Bearish)":
    filtered_df = filtered_df[filtered_df["Signal"].str.contains("BEAR|PDL|15m Low")]
elif filter_option == "Dual Breakouts/Breakdowns Only":
    filtered_df = filtered_df[filtered_df["Signal"].str.contains("STRONG")]

# Sort by Daily % descending by default
filtered_df = filtered_df.sort_values(by="Daily %", ascending=False).reset_index(drop=True)

# Color Formatting Functions
def color_pct(val):
    if isinstance(val, (int, float)):
        if val > 0:
            return "color: #00c853; font-weight: 600;"
        elif val < 0:
            return "color: #ff1744; font-weight: 600;"
    return ""

def highlight_signal(val):
    if "STRONG BULL" in str(val):
        return "background-color: rgba(0, 200, 83, 0.25); color: #00e676; font-weight: bold;"
    elif "STRONG BEAR" in str(val):
        return "background-color: rgba(255, 23, 68, 0.25); color: #ff5252; font-weight: bold;"
    elif "Crossed PDH" in str(val) or "Crossed 15m High" in str(val):
        return "background-color: rgba(0, 200, 83, 0.12); color: #69f0ae;"
    elif "Crossed PDL" in str(val) or "Crossed 15m Low" in str(val):
        return "background-color: rgba(255, 23, 68, 0.12); color: #ff8a80;"
    return "color: #9e9e9e;"

pct_cols = ["Daily %", "5m %", "10m %", "15m %", "30m %", "1h %", "4h %"]

styled_df = (
    filtered_df.style
    .map(color_pct, subset=pct_cols)
    .map(highlight_signal, subset=["Signal"])
    .format({
        "LTP": "{:,.2f}",
        "PDH": "{:,.2f}",
        "PDL": "{:,.2f}",
        "15m High": "{:,.2f}",
        "15m Low": "{:,.2f}",
        "Daily %": "{:+.2f}%",
        "5m %": "{:+.2f}%",
        "10m %": "{:+.2f}%",
        "15m %": "{:+.2f}%",
        "30m %": "{:+.2f}%",
        "1h %": "{:+.2f}%",
        "4h %": "{:+.2f}%",
    })
)

st.dataframe(
    styled_df,
    use_container_width=True,
    height=650,
    hide_index=True
)

