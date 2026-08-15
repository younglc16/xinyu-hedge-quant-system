# -*- coding: utf-8 -*-
"""技术指标与战法信号（对应「美股波段战法系统」skill）。

- KDJ(9,3,3) / RSI(14) / MA5/10/20/60 / 量比
- 战法一：KDJ 超卖(买)/超买(卖)
- 战法四：五日线纪律（2.5% 牛股带 / 7.5% 止损线 / 3日-7日放量 / 13-27日分歧期）
"""
import numpy as np
import pandas as pd


# ---------------- 基础指标 ----------------

def kdj(df, n=9, m1=3, m2=3):
    low_n = df["low"].rolling(n, min_periods=1).min()
    high_n = df["high"].rolling(n, min_periods=1).max()
    rsv = (df["close"] - low_n) / (high_n - low_n) * 100
    k = rsv.ewm(alpha=1 / m1, adjust=False).mean()
    d = k.ewm(alpha=1 / m2, adjust=False).mean()
    return k, d, 3 * k - 2 * d


def rsi(close, period=14):
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = -delta.clip(upper=0).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss
    return 100 - 100 / (1 + rs)




def macd(close, fast=12, slow=26, signal=9):
    """MACD 指标：返回 DIF(快线) / DEA(慢线) / MACD柱(hist)。"""
    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    dif = ema_fast - ema_slow
    dea = dif.ewm(span=signal, adjust=False).mean()
    hist = (dif - dea) * 2
    return dif, dea, hist

def add_indicators(df):
    """给日线 DataFrame 增加全部指标列，返回新 DataFrame。"""
    out = df.copy()
    out["MA5"] = out["close"].rolling(5).mean()
    out["MA10"] = out["close"].rolling(10).mean()
    out["MA20"] = out["close"].rolling(20).mean()
    out["MA60"] = out["close"].rolling(60).mean()
    k, d, j = kdj(out)
    out["K"] = k
    out["D"] = d
    out["J"] = j
    out["RSI"] = rsi(out["close"])
    dif, dea, hist = macd(out["close"])
    out["DIF"] = dif
    out["DEA"] = dea
    out["MACD"] = hist
    out["Dev5"] = (out["close"] / out["MA5"] - 1) * 100
    vol20 = out["volume"].rolling(20).mean()
    out["VR3"] = out["volume"].rolling(3).mean() / vol20
    out["VR7"] = out["volume"].rolling(7).mean() / vol20
    return out


# ---------------- 战法信号 ----------------

def signal_checks(df):
    """按「美股波段战法系统」输出信号字典。df 需先 add_indicators。"""
    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else last
    n = len(df)
    checks = {}

    # 1) KDJ 战法
    j_now, j_prev = last["J"], prev["J"]
    checks["kdj"] = {
        "J值": round(float(j_now), 1),
        "前日J值": round(float(j_prev), 1),
        "状态": "超卖(买点区)" if j_now < 0 else ("超买(卖点区)" if j_now > 100 else ("偏超买" if j_now > 80 else "中性")),
        "信号": ("J<-0 超卖 → 战法一买点区" if j_now < 0
                 else ("J>100 超买 → 战法一卖点区" if j_now > 100
                       else ("J>80 偏超买 → 减仓观察" if j_now > 80 else "J 中性，等待极端值"))),
    }


    # 1.5) KDJ 金叉/死叉（做多/做空最新状态）
    try:
        _crosses = find_kdj_cross_signals(df)
        _goldens = [x for x in _crosses if x[1] == "golden"]
        _deaths = [x for x in _crosses if x[1] == "death"]
        _lg = _goldens[-1] if _goldens else None
        _ld = _deaths[-1] if _deaths else None
        if _lg and (not _ld or _lg[0] > _ld[0]):
            _cur = "金叉区 → 做多参考"
        elif _ld:
            _cur = "死叉区 → 做空参考"
        else:
            _cur = "无明显金叉/死叉，观望"
        checks["kdj_cross"] = {
            "最近金叉": ("%s · %s" % (_lg[0].strftime("%Y-%m-%d"), _lg[4])) if _lg else "无",
            "最近死叉": ("%s · %s" % (_ld[0].strftime("%Y-%m-%d"), _ld[4])) if _ld else "无",
            "当前状态": _cur,
        }
    except Exception:
        checks["kdj_cross"] = {"当前状态": "数据不足"}    # 2) 五日线纪律
    dev5 = float(last["Dev5"])
    ma5 = float(last["MA5"])
    above_ma5 = bool(last["close"] > ma5)
    checks["ma5"] = {
        "收盘价": round(float(last["close"]), 2),
        "MA5": round(ma5, 2),
        "偏离MA5": f"{dev5:+.2f}%",
        "站上5日线": "是" if above_ma5 else "否",
        "信号": ("站上5日线，偏离 %.2f%%（牛股带≤2.5%% | 纪律线7.5%%）" % dev5 if above_ma5
                 else "跌破5日线，短线走弱"),
    }

    # 3) 放量要求（战法：3日内 / 7日内放巨量）
    vr3 = float(last["VR3"]) if not np.isnan(last["VR3"]) else 1.0
    vr7 = float(last["VR7"]) if not np.isnan(last["VR7"]) else 1.0
    big3 = vr3 >= 1.5
    big7 = vr7 >= 1.3
    checks["volume"] = {
        "3日量比(20日均)": round(vr3, 2),
        "7日量比(20日均)": round(vr7, 2),
        "3日内放巨量": "是" if big3 else "否",
        "7日内放巨量": "是" if big7 else "否",
        "信号": "量能确认" if (big3 and big7) else ("量能部分确认" if (big3 or big7) else "量能未确认(反弹需谨慎)"),
    }

    # 4) 均线状态
    ma5v, ma10v, ma20v = float(last["MA5"]), float(last["MA10"]), float(last["MA20"])
    ma60v = float(last["MA60"]) if not np.isnan(last["MA60"]) else float("nan")
    bull = ma5v > ma20v > ma60v if not np.isnan(ma60v) else ma5v > ma20v
    checks["ma"] = {
        "MA5/10/20/60": f"{ma5v:.2f} / {ma10v:.2f} / {ma20v:.2f} / {ma60v:.2f}" if not np.isnan(ma60v) else f"{ma5v:.2f} / {ma10v:.2f} / {ma20v:.2f} / -",
        "多头排列": "是" if bull else "否",
        "信号": "均线多头排列(MA5>MA20>MA60)" if bull else "未形成多头排列",
    }

    # 5) 分歧周期（13-27 日）与近期极值
    seg = df.iloc[-27:]
    low27, high27 = float(seg["low"].min()), float(seg["high"].max())
    low_idx = seg["low"].idxmin()
    days_since_low = len(df.loc[low_idx:])
    checks["cycle"] = {
        "近27日低点": round(low27, 2),
        "近27日高点": round(high27, 2),
        "分歧期位置": f"自低点 {low_idx:%m-%d} 以来第 {days_since_low} 个交易日" + ("（13-27日分歧期参考）" if days_since_low <= 27 else "（已过27日分歧期）"),
        "信号": f"近27日区间 {low27:.2f}~{high27:.2f}，低点 {low_idx:%m-%d}",
    }

    # 6) 60日新高/新低
    low60 = float(df["low"].iloc[-60:].min()) if n >= 60 else float(df["low"].min())
    high60 = float(df["high"].iloc[-60:].max()) if n >= 60 else float(df["high"].max())
    checks["range60"] = {
        "60日低/高": f"{low60:.2f} / {high60:.2f}",
        "创新低": "是" if last["low"] <= low60 else "否",
        "创新高": "是" if last["high"] >= high60 else "否",
    }


    # 7) MACD + KDJ 双指标共振战法（金叉/死叉/零轴/背离）
    try:
        dif0, dea0 = float(last["DIF"]), float(last["DEA"])
        dif1, dea1 = float(prev["DIF"]), float(prev["DEA"])
        macd_cross_up = (dif1 <= dea1) and (dif0 > dea0)      # DIF 上穿 DEA -> 金叉
        macd_cross_dn = (dif1 >= dea1) and (dif0 < dea0)      # DIF 下穿 DEA -> 死叉
        k0, d0 = float(last["K"]), float(last["D"])
        k1, d1 = float(prev["K"]), float(prev["D"])
        kdj_cross_up = (k1 <= d1) and (k0 > d0)
        kdj_cross_dn = (k1 >= d1) and (k0 < d0)
        above_zero = dif0 > 0
        below_zero = dif0 < 0
        # 双指标共振：同一天 MACD 与 KDJ 同时金叉/死叉
        reso_up = macd_cross_up and kdj_cross_up
        reso_dn = macd_cross_dn and kdj_cross_dn

        if reso_up:
            action = "双指标共振金叉 → 进场好时机"
        elif above_zero and kdj_cross_up and not macd_cross_dn:
            action = "MACD零轴上+KDJ金叉 → 可进场（MACD未死叉/顶背离）"
        elif above_zero and kdj_cross_dn:
            action = "MACD零轴上+KDJ死叉 → 多为洗盘，可继续持仓"
        elif below_zero and kdj_cross_up:
            action = "MACD零轴下+KDJ金叉 → 警惕主力诱多，不追"
        elif below_zero and kdj_cross_dn or reso_dn:
            action = "MACD零轴下/双死叉 → 果断离场"
        elif macd_cross_dn:
            action = "MACD死叉 → 减仓/离场观察"
        else:
            action = "无共振信号，等待金叉/死叉确认"
        checks["macd_kdj"] = {
            "DIF": round(dif0, 3),
            "DEA": round(dea0, 3),
            "MACD柱": round(float(last["MACD"]), 3),
            "MACD位置": "零轴上方" if above_zero else ("零轴下方" if below_zero else "零轴附近"),
            "MACD金叉": "是" if macd_cross_up else "否",
            "MACD死叉": "是" if macd_cross_dn else "否",
            "KDJ金叉": "是" if kdj_cross_up else "否",
            "KDJ死叉": "是" if kdj_cross_dn else "否",
            "双指标共振": "金叉共振" if reso_up else ("死叉共振" if reso_dn else "无"),
            "信号": action,
        }
    except Exception:
        checks["macd_kdj"] = {"信号": "MACD 数据不足"}

    return checks


def find_j_signals(df):
    """返回 J 值战法信号点：(date, type)。type in {buy(超卖), sell(超买)}"""
    pts = []
    j = df["J"]
    prev = j.shift(1)
    for i in range(1, len(j)):
        if prev.iloc[i] >= 0 and j.iloc[i] < 0:
            pts.append((df.index[i], "buy"))
        if prev.iloc[i] <= 100 and j.iloc[i] > 100:
            pts.append((df.index[i], "sell"))
        if prev.iloc[i] <= 80 and j.iloc[i] > 80:
            pts.append((df.index[i], "sell_warn"))
    return pts


def find_kdj_cross_signals(df):
    """返回 KDJ 金叉/死叉信号点列表（做多/做空）。

    金叉 = K 线上穿 D 线（做多）；死叉 = K 线下穿 D 线（做空）。
    按交叉位置强弱分级：
      - 低位金叉（D<=20）强做多；中位金叉（20<D<=50）做多；高位金叉（D>50）追高谨慎
      - 高位死叉（D>=80）强做空；中位死叉（50<=D<80）做空；低位死叉（D<50）杀跌谨慎
    同方向 3 个交易日内重复交叉只保留第一次，减少震荡噪音。
    返回 [(date, kind, zone, strength, label), ...]，kind∈{golden, death}，zone∈{low, mid, high}。
    """
    pts = []
    k, d = df["K"], df["D"]
    last_idx = {"golden": -99, "death": -99}
    for i in range(1, len(df)):
        k0, d0 = float(k.iloc[i]), float(d.iloc[i])
        k1, d1 = float(k.iloc[i - 1]), float(d.iloc[i - 1])
        if k1 <= d1 and k0 > d0:
            if i - last_idx["golden"] < 3:
                last_idx["golden"] = i
                continue
            last_idx["golden"] = i
            if d0 <= 20:
                zone, strength, label = "low", "强", "低位金叉 · 强做多"
            elif d0 <= 50:
                zone, strength, label = "mid", "中", "中位金叉 · 做多"
            else:
                zone, strength, label = "high", "弱", "高位金叉 · 追高谨慎"
            pts.append((df.index[i], "golden", zone, strength, label))
        elif k1 >= d1 and k0 < d0:
            if i - last_idx["death"] < 3:
                last_idx["death"] = i
                continue
            last_idx["death"] = i
            if d0 >= 80:
                zone, strength, label = "high", "强", "高位死叉 · 强做空"
            elif d0 >= 50:
                zone, strength, label = "mid", "中", "中位死叉 · 做空"
            else:
                zone, strength, label = "low", "弱", "低位死叉 · 杀跌谨慎"
            pts.append((df.index[i], "death", zone, strength, label))
    return pts

def sell_plan_3221(cost, price):
    """3221 分批卖出进度。cost=成本价, price=现价。"""
    if not cost or cost <= 0:
        return None
    gain = (price / cost - 1) * 100
    steps = [
        (20, 30, "涨 20% → 卖 30%"),
        (30, 20, "再涨 10% → 卖 20%"),
        (50, 20, "累计约 50% → 再卖 20%"),
        (float("inf"), 10, "继续上涨 → 卖 10%"),
    ]
    done, pending = [], []
    for threshold, pct, label in steps:
        if gain >= threshold:
            done.append((threshold, pct, label))
        else:
            pending.append((threshold, pct, label))
    return {"gain_pct": round(gain, 2), "done": done, "pending": pending}