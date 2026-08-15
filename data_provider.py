# -*- coding: utf-8 -*-
"""数据层：akshare(新浪美股) 为主，yfinance 兜底，Finnhub 可选实时。

对外主要函数：
    get_daily(symbol, days)        -> DataFrame(open/high/low/close/volume)
    get_index_daily(symbol, days)  -> 同上（指数/ETF）
    get_minute(symbol)             -> 尽力而为的分钟线（可失败）
    get_realtime_quote(symbol)     -> 最新价/涨跌幅（尽力而为）
    get_company_profile(symbol)    -> 基础信息字典（尽力而为）
"""
import datetime as dt
import os

import pandas as pd

# ---------------- 观察列表与赛道映射 ----------------

WATCHLIST = [
    ("NVDA", "英伟达 · AI算力芯片"),
    ("MU", "美光 · 存储芯片"),
    ("SPIR", "Spire · 卫星(AGI太空)"),
    ("AMD", "AMD · 芯片"),
    ("TSM", "台积电 · 半导体代工"),
    ("SMCI", "超微 · AI算力硬件"),
    ("AVGO", "博通 · 芯片/ASIC"),
    ("VRT", "Vertiv · AI电力/液冷"),
]

SECTOR_MAP = {
    "NVDA": "半导体芯片 / AI算力",
    "MU": "存储芯片 / 半导体",
    "SPIR": "AGI太空 / 卫星",
    "AMD": "半导体芯片",
    "TSM": "半导体代工",
    "SMCI": "AI算力硬件",
    "AVGO": "半导体芯片 / ASIC",
    "VRT": "AI电力 / 液冷",
    "CEG": "核电 / AI电力",
    "FCX": "稀缺资源 / 铜",
    "LUNR": "AGI太空 / 登月",
    "RKLB": "AGI太空 / 火箭",
    "ROK": "机器人",
    "ISRG": "机器人 / 手术",
    "PLTR": "AI软件",
    "CRDO": "AI算力 / 高速互联",
    "ANET": "AI算力 / 网络",
    "MU.PH": "存储芯片（韩·海力士参考）",
}

INDEX_CHOICES = {
    "QQQ": "纳斯达克100 (科技大盘)",
    "SPY": "标普500 (全市场)",
    "DIA": "道琼斯30",
}


# ---------------- 本地 .env 配置（FINNHUB_API_KEY 等） ----------------

def _load_env(path=".env"):
    """极简 .env 解析：把项目目录下的 .env 键值注入环境变量。"""
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fp:
            for line in fp:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()


# ---------------- 缓存工具 ----------------

_TTL_CACHE = {}


def _cached(key, ttl_seconds, producer):
    """极简 TTL 缓存：ttl_seconds 内直接复用。"""
    now = dt.datetime.now()
    hit = _TTL_CACHE.get(key)
    if hit and (now - hit[0]).total_seconds() < ttl_seconds:
        return hit[1]
    try:
        value = producer()
    except Exception:
        value = None
    _TTL_CACHE[key] = (now, value)
    return value


def _norm_symbol(symbol: str) -> str:
    s = symbol.strip().upper()
    # 去掉 akshare 不认识的尾部（如 .US / .PH）
    if "." in s:
        s = s.split(".")[0]
    return s


# ---------------- 日线数据 ----------------

def get_daily(symbol: str, days: int = 250):
    """获取美股日线（前复权）。akshare 新浪 -> yfinance 兜底。"""
    s = _norm_symbol(symbol)

    def from_akshare():
        import akshare as ak
        df = ak.stock_us_daily(symbol=s, adjust="qfq")
        if df is None or df.empty:
            return None
        df = df.rename(columns=str.lower)
        df["date"] = pd.to_datetime(df["date"])
        df = df.set_index("date").sort_index()
        df = df[["open", "high", "low", "close", "volume"]].astype(float)
        return df.tail(days)

    def from_yfinance():
        import yfinance as yf
        df = yf.download(s, period=f"{max(days, 60)}d", interval="1d",
                         progress=False, auto_adjust=True, threads=False)
        if df is None or df.empty:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = df[["Open", "High", "Low", "Close", "Volume"]]
        df.columns = ["open", "high", "low", "close", "volume"]
        df.index = pd.to_datetime(df.index)
        return df.tail(days)

    df = _cached(f"daily:{s}:{days}", 300, from_akshare)
    if df is None:
        df = _cached(f"daily_yf:{s}:{days}", 600, from_yfinance)
    return df


def get_index_daily(symbol: str, days: int = 120):
    """指数/ETF 日线，同 get_daily。"""
    return get_daily(symbol, days=days)


# ---------------- 周期重采样：周线 / 月线 ----------------

def _resample(df, rule):
    """OHLC 重采样：open=首、high=max、low=min、close=末、volume=sum。"""
    df = df[~df.index.duplicated(keep="last")].sort_index()
    out = pd.DataFrame({
        "open": df["open"].resample(rule).first(),
        "high": df["high"].resample(rule).max(),
        "low": df["low"].resample(rule).min(),
        "close": df["close"].resample(rule).last(),
        "volume": df["volume"].resample(rule).sum(),
    }).dropna()
    return out


def get_weekly(symbol: str, days: int = 700):
    """周线（每周五收盘为周期末）。"""
    daily = get_daily(symbol, days=days)
    if daily is None or daily.empty:
        return None
    try:
        return _resample(daily, "W-FRI")
    except Exception:
        return _resample(daily, "W")


def get_monthly(symbol: str, days: int = 1300):
    """月线（自然月末为周期末）。"""
    daily = get_daily(symbol, days=days)
    if daily is None or daily.empty:
        return None
    try:
        return _resample(daily, "ME")
    except Exception:
        return _resample(daily, "M")


# ---------------- 分钟线 / 实时 ----------------

def get_minute(symbol: str):
    """分钟线（尽力而为）。yfinance 1m -> akshare 东财。失败返回 None。"""
    s = _norm_symbol(symbol)

    def from_yf():
        import yfinance as yf
        df = yf.download(s, period="1d", interval="1m", progress=False,
                         auto_adjust=True, threads=False)
        if df is None or df.empty:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = df[["Open", "High", "Low", "Close", "Volume"]]
        df.columns = ["open", "high", "low", "close", "volume"]
        df.index = pd.to_datetime(df.index)
        return df

    return _cached(f"min:{s}", 120, from_yf)


def get_intraday(symbol: str, market_codes=("105", "106", "107")):
    """美股分时（1分钟K线）。优先级：Finnhub(需Key) -> 东财 -> yfinance。
    全部失败返回 None。"""
    s = _norm_symbol(symbol)

    def from_finnhub():
        key = os.environ.get("FINNHUB_API_KEY", "").strip()
        if not key:
            return None
        import requests
        to_ts = int(dt.datetime.now().timestamp())
        from_ts = to_ts - 2 * 86400
        r = requests.get("https://finnhub.io/api/v1/stock/candle",
                         params={"symbol": s, "resolution": "1",
                                 "from": from_ts, "to": to_ts, "token": key},
                         timeout=10)
        if not r.ok:
            return None
        j = r.json()
        if j.get("s") != "ok" or not j.get("t"):
            return None
        out = pd.DataFrame({
            "time": pd.to_datetime(j["t"], unit="s"),
            "open": j["o"], "high": j["h"], "low": j["l"],
            "close": j["c"], "volume": j["v"],
        }).set_index("time").sort_index()
        return out

    def from_akshare():
        import akshare as ak
        end = dt.datetime.now() + dt.timedelta(days=1)
        start = end - dt.timedelta(days=3)
        for code in market_codes:
            try:
                df = ak.stock_us_hist_min_em(
                    symbol=f"{code}.{s}",
                    start_date=start.strftime("%Y-%m-%d 09:30:00"),
                    end_date=end.strftime("%Y-%m-%d 23:59:00"))
                if df is None or df.empty:
                    continue
                df = df.rename(columns={"时间": "time", "开盘": "open", "最高": "high",
                                        "最低": "low", "收盘": "close", "成交量": "volume"})
                df = df[["time", "open", "high", "low", "close", "volume"]]
                df["time"] = pd.to_datetime(df["time"])
                df = df.set_index("time").sort_index()
                df = df.apply(pd.to_numeric, errors="coerce").dropna()
                return df
            except Exception:
                continue
        return None

    df = _cached(f"intraday_fh:{s}", 120, from_finnhub)
    if df is None or df.empty:
        df = _cached(f"intraday:{s}", 120, from_akshare)
    if df is None or df.empty:
        # 兜底：yfinance 5 分钟线（可能被限流）
        def from_yf():
            import yfinance as yf
            d = yf.download(s, period="1d", interval="5m", progress=False,
                            threads=False, auto_adjust=True)
            if d is None or d.empty:
                return None
            if isinstance(d.columns, pd.MultiIndex):
                d.columns = d.columns.get_level_values(0)
            d = d[["Open", "High", "Low", "Close", "Volume"]]
            d.columns = ["open", "high", "low", "close", "volume"]
            d.index = pd.to_datetime(d.index)
            return d
        df = _cached(f"intraday_yf:{s}", 300, from_yf)
    return df


def get_realtime_quote(symbol: str):
    """最新报价（尽力而为）：Finnhub Key > yfinance 1m 最后一根。"""
    s = _norm_symbol(symbol)
    key = os.environ.get("FINNHUB_API_KEY", "").strip()
    if key:
        try:
            import requests
            r = requests.get(
                "https://finnhub.io/api/v1/quote",
                params={"symbol": s, "token": key}, timeout=10)
            if r.ok:
                j = r.json()
                if j.get("c"):
                    return {"price": j["c"], "change_pct": j.get("dp"),
                            "open": j.get("o"), "high": j.get("h"),
                            "low": j.get("l"), "source": "Finnhub"}
        except Exception:
            pass
    m = _cached(f"min:{s}", 120, lambda: get_minute(s))
    if m is not None and not m.empty:
        last = m.iloc[-1]
        prev = m.iloc[-2] if len(m) > 1 else last
        chg = (last["close"] / prev["close"] - 1) * 100 if prev["close"] else None
        return {"price": last["close"], "change_pct": chg,
                "open": last["open"], "high": last["high"], "low": last["low"],
                "source": "yfinance-1m"}
    return None


def get_company_profile(symbol: str):
    """公司基础信息（尽力而为，失败返回 None）。"""
    s = _norm_symbol(symbol)

    def from_yf():
        import yfinance as yf
        t = yf.Ticker(s)
        fi = t.fast_info
        out = {"name": str(getattr(fi, "last_price", "") and t.info.get("shortName", s))}
        try:
            out["shortName"] = t.info.get("shortName", s)
        except Exception:
            out["shortName"] = s
        out["pe"] = getattr(fi, "last_price", None)
        return out

    return _cached(f"profile:{s}", 3600, from_yf)