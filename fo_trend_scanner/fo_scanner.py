# =====================================================================
# NSE F&O TREND SCANNER -> TELEGRAM  (Yahoo Finance, GitHub Actions)
# LONG+SECTOR  : top 10 (or fewer)
# SHORT+SECTOR : top 10 (or fewer)
# LONG_ONLY    : top 2  (or fewer)
# =====================================================================
import os, time, datetime as dt
import numpy as np
import pandas as pd
import requests
import yfinance as yf
import pytz

IST = pytz.timezone("Asia/Kolkata")

def _env(*names):
    """Return the first non-empty env var among the given names."""
    for n in names:
        v = os.environ.get(n, "").strip()
        if v:
            return v
    return ""

BOT_TOKEN = _env("TELEGRAM_BOT_KEY", "TELEGRAM_BOT_TOKEN", "BOT_TOKEN", "BOT_KEY")
CHAT_ID   = _env("TELEGRAM_CHAT_ID", "CHAT_ID")
FORCE_RUN = os.environ.get("FORCE_RUN", "false").lower() == "true"

# ---------------- CONFIG ----------------
EMA_LEN = 20
WIN, MIN_DAYS = 10, 5
SECTOR_WIN, SECTOR_MIN = 10, 5
LONG_ONLY_EXCLUSIVE = True
TOP_N_LONG, TOP_N_SHORT, TOP_N_LONGONLY = 10, 10, 2

# ---------------- NSE HOLIDAYS (VERIFY against NSE circular) ----------------
NSE_HOLIDAYS = {
    "2026-12-25",
    # add the remaining weekday holidays from the official NSE circular
}

def is_trading_day(d):
    return d.weekday() < 5 and d.isoformat() not in NSE_HOLIDAYS

# ---------------- UNIVERSE ----------------
STOCK_SECTOR = {
    "HDFCBANK":"BANK","ICICIBANK":"BANK","KOTAKBANK":"BANK","AXISBANK":"BANK","INDUSINDBK":"BANK",
    "FEDERALBNK":"BANK","IDFCFIRSTB":"BANK","BANDHANBNK":"BANK","AUBANK":"BANK","RBLBANK":"BANK",
    "SBIN":"PSUBANK","BANKBARODA":"PSUBANK","PNB":"PSUBANK","CANBK":"PSUBANK","UNIONBANK":"PSUBANK",
    "BAJFINANCE":"FINSVC","BAJAJFINSV":"FINSVC","CHOLAFIN":"FINSVC","MUTHOOTFIN":"FINSVC",
    "SHRIRAMFIN":"FINSVC","HDFCLIFE":"FINSVC","SBILIFE":"FINSVC","ICICIPRULI":"FINSVC",
    "ICICIGI":"FINSVC","LICHSGFIN":"FINSVC","PFC":"FINSVC","RECLTD":"FINSVC",
    "MANAPPURAM":"FINSVC","SBICARD":"FINSVC","HDFCAMC":"FINSVC",
    "TCS":"IT","INFY":"IT","WIPRO":"IT","HCLTECH":"IT","TECHM":"IT","LTIM":"IT",
    "PERSISTENT":"IT","COFORGE":"IT","MPHASIS":"IT","OFSS":"IT",
    "MARUTI":"AUTO","TATAMOTORS":"AUTO","M&M":"AUTO","BAJAJ-AUTO":"AUTO","EICHERMOT":"AUTO",
    "HEROMOTOCO":"AUTO","TVSMOTOR":"AUTO","ASHOKLEY":"AUTO","BHARATFORG":"AUTO","BOSCHLTD":"AUTO",
    "MOTHERSON":"AUTO","BALKRISIND":"AUTO","APOLLOTYRE":"AUTO","MRF":"AUTO",
    "SUNPHARMA":"PHARMA","DRREDDY":"PHARMA","CIPLA":"PHARMA","DIVISLAB":"PHARMA","LUPIN":"PHARMA",
    "AUROPHARMA":"PHARMA","TORNTPHARM":"PHARMA","ZYDUSLIFE":"PHARMA","ALKEM":"PHARMA",
    "BIOCON":"PHARMA","GLENMARK":"PHARMA","APOLLOHOSP":"PHARMA",
    "HINDUNILVR":"FMCG","ITC":"FMCG","NESTLEIND":"FMCG","BRITANNIA":"FMCG","DABUR":"FMCG",
    "GODREJCP":"FMCG","MARICO":"FMCG","COLPAL":"FMCG","TATACONSUM":"FMCG","VBL":"FMCG","UBL":"FMCG",
    "TATASTEEL":"METAL","JSWSTEEL":"METAL","HINDALCO":"METAL","VEDL":"METAL","SAIL":"METAL",
    "JINDALSTEL":"METAL","NMDC":"METAL","NATIONALUM":"METAL","HINDZINC":"METAL","COALINDIA":"METAL",
    "RELIANCE":"ENERGY","ONGC":"ENERGY","NTPC":"ENERGY","POWERGRID":"ENERGY","BPCL":"ENERGY",
    "IOC":"ENERGY","GAIL":"ENERGY","TATAPOWER":"ENERGY","ADANIGREEN":"ENERGY","ADANIENSOL":"ENERGY",
    "PETRONET":"ENERGY","OIL":"ENERGY","HINDPETRO":"ENERGY","IGL":"ENERGY",
    "DLF":"REALTY","GODREJPROP":"REALTY","OBEROIRLTY":"REALTY","PRESTIGE":"REALTY","LODHA":"REALTY",
    "LT":"MARKET","ADANIENT":"MARKET","ADANIPORTS":"MARKET","ULTRACEMCO":"MARKET",
    "GRASIM":"MARKET","ASIANPAINT":"MARKET","TITAN":"MARKET","BHARTIARTL":"MARKET",
    "INDIGO":"MARKET","DMART":"MARKET","HAL":"MARKET","BEL":"MARKET","TRENT":"MARKET",
    "SIEMENS":"MARKET","ABB":"MARKET","POLYCAB":"MARKET","HAVELLS":"MARKET","PIDILITIND":"MARKET",
}

SECTOR_INDEX = {
    "BANK":"^NSEBANK", "IT":"^CNXIT", "AUTO":"^CNXAUTO", "PHARMA":"^CNXPHARMA",
    "FMCG":"^CNXFMCG", "METAL":"^CNXMETAL", "ENERGY":"^CNXENERGY", "REALTY":"^CNXREALTY",
    "FINSVC":"NIFTY_FIN_SERVICE.NS", "PSUBANK":"^CNXPSUBANK", "MARKET":"^NSEI",
}

def yf_symbol(sym):
    return sym + ".NS"

# ---------------- DATA ----------------
def download(tickers, period="9mo"):
    df = yf.download(tickers, period=period, interval="1d", group_by="ticker",
                     auto_adjust=False, progress=False, threads=True)
    out = {}
    for t in tickers:
        try:
            s = df[t]["Close"].dropna()
            if len(s) >= 30:
                out[t] = s
        except Exception:
            pass
    return out

def metrics(close):
    ema = close.ewm(span=EMA_LEN, adjust=False).mean()
    chg = close.diff()
    up = int((chg > 0).rolling(WIN).sum().iloc[-1])
    dn = int((chg < 0).rolling(WIN).sum().iloc[-1])
    return float(close.iloc[-1]), float(ema.iloc[-1]), up, dn

def sector_state(close):
    ema = close.ewm(span=EMA_LEN, adjust=False).mean()
    chg = close.diff()
    up = (chg > 0).rolling(SECTOR_WIN).sum().iloc[-1]
    dn = (chg < 0).rolling(SECTOR_WIN).sum().iloc[-1]
    if close.iloc[-1] > ema.iloc[-1] and up >= SECTOR_MIN: return 1
    if close.iloc[-1] < ema.iloc[-1] and dn >= SECTOR_MIN: return -1
    return 0

# ---------------- TELEGRAM ----------------
def send_telegram(text):
    if not BOT_TOKEN or not CHAT_ID:
        print("Telegram secrets missing; printing instead:\n", text)
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    chunks, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > 4000:
            chunks.append(cur); cur = ""
        cur += line + "\n"
    if cur:
        chunks.append(cur)
    for c in chunks:
        r = requests.post(url, data={"chat_id": CHAT_ID, "text": c, "parse_mode": "HTML"}, timeout=20)
        if not r.ok:
            print("Telegram error:", r.status_code, r.text[:200])
        time.sleep(0.5)

def fmt_block(title, full_n, picked, day_col):
    lines = [f"<b>{title}</b>  ({len(picked)} of {full_n} signals)"]
    if picked.empty:
        lines.append("No signals generated.")
    else:
        label = "Up" if day_col == "up_days_10" else "Down"
        for i, r in picked.iterrows():
            lines.append(f"{i+1}. <b>{r.symbol}</b> | Rs {r.close} | {label} days: {r[day_col]}/10 "
                         f"| {r.pct_vs_ema:+.2f}% vs EMA20 | {r.sector}")
    return "\n".join(lines)

def top(df, col, n):
    if df.empty:
        return df
    asc = col == "down_days_10"
    return df.sort_values([col, "pct_vs_ema"], ascending=[False, asc]).head(n).reset_index(drop=True)

# ---------------- MAIN ----------------
def main():
    now = dt.datetime.now(IST)
    if not FORCE_RUN and not is_trading_day(now.date()):
        print(f"{now.date()} is not an NSE trading day. Exiting.")
        return

    syms = sorted(STOCK_SECTOR)
    stock_px  = download([yf_symbol(s) for s in syms])
    sector_px = download(list(SECTOR_INDEX.values()))

    sec_state = {n: sector_state(sector_px[t]) for n, t in SECTOR_INDEX.items() if t in sector_px}
    if "MARKET" not in sec_state:
        send_telegram("F&O trend scanner error: NIFTY 50 data unavailable.")
        return

    rows = []
    for sym in syms:
        tk = yf_symbol(sym)
        if tk not in stock_px:
            continue
        close, ema, up, dn = metrics(stock_px[tk])
        sector = STOCK_SECTOR[sym]
        if sector not in sec_state:
            sector = "MARKET"
        sec = sec_state[sector]

        long_base  = close > ema and up >= MIN_DAYS
        short_base = close < ema and dn >= MIN_DAYS
        flag = None
        if long_base and sec == 1:
            flag = "LONG+SECTOR"
        elif long_base and (sec != 1 or not LONG_ONLY_EXCLUSIVE):
            flag = "LONG_ONLY"
        elif short_base and sec == -1:
            flag = "SHORT+SECTOR"
        if flag:
            rows.append({"flag": flag, "symbol": sym, "close": round(close, 2),
                         "pct_vs_ema": round((close/ema - 1) * 100, 2),
                         "up_days_10": up, "down_days_10": dn, "sector": sector})

    session = "OPEN 09:15" if now.hour < 12 else "CLOSE 15:15"
    header = f"<b>NSE F&O Trend Signals - {session}</b>\n{now.strftime('%d-%b-%Y %H:%M IST')}"
    res = pd.DataFrame(rows)
    if res.empty:
        send_telegram(header + "\n\nNo signals generated.")
        return

    L  = res[res.flag == "LONG+SECTOR"]
    S  = res[res.flag == "SHORT+SECTOR"]
    LO = res[res.flag == "LONG_ONLY"]
    msg = "\n\n".join([
        header,
        fmt_block("LONG+SECTOR",  len(L),  top(L,  "up_days_10",   TOP_N_LONG),     "up_days_10"),
        fmt_block("SHORT+SECTOR", len(S),  top(S,  "down_days_10", TOP_N_SHORT),    "down_days_10"),
        fmt_block("LONG_ONLY",    len(LO), top(LO, "up_days_10",   TOP_N_LONGONLY), "up_days_10"),
    ])
    send_telegram(msg)
    print(msg)

if __name__ == "__main__":
    main()
