# -*- coding: utf-8 -*-
"""鑫煜投资对冲量化系统 (XinYu Hedge Quant System) —— Streamlit 仪表盘。

运行：streamlit run app.py
数据：akshare(新浪) 日线为主，yfinance 兜底，Finnhub(可选 Key) 实时。
"""
import datetime as dt

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

import data_provider as dp
from indicators import add_indicators, signal_checks, find_kdj_cross_signals, sell_plan_3221
from scoring import market_temperature, temperature_history, five_dim_score, quality_x_timing
from decision_card import build_decision_card
import master_insights as mi
import short_system as ss
import os

import shortterm as stm
import ai_berkshire as ab
import skills_center as sc

st.set_page_config(page_title="鑫煜投资量化对冲交易系统", layout="wide",
                   page_icon="📈", initial_sidebar_state="expanded")


def _load_style():
    """白金色主界面；右上角美国国徽（老鹰）固定角标，不阻挡交互。"""
    import base64
    _dir = os.path.dirname(__file__)
    def _b64file(name):
        try:
            with open(os.path.join(_dir, "assets", name), "rb") as _f:
                return base64.b64encode(_f.read()).decode()
        except Exception:
            return ""
    _corner = _b64file("eagle_badge.png")
    _corner_img = ("url(\"data:image/png;base64," + _corner + "\")" if _corner else "none")
    return """
    <style>
    [data-testid="stAppViewContainer"] {
        background: linear-gradient(170deg, #ffffff 0%, #fffaf2 55%, #fdf3dd 100%);
    }
    [data-testid="stHeader"] { background: transparent; }
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #fffdf8, #fbf3e0);
        border-right: 1px solid rgba(201,162,39,0.25);
    }
    [data-testid="stSidebar"] img { border-radius: 10px; box-shadow: 0 2px 10px rgba(201,162,39,0.18); }
    .xinyu-dollar-corner {
        position: fixed;
        top: 70px;
        right: 22px;
        width: 210px;
        height: 210px;
        background: """ + _corner_img + """ no-repeat center / contain;
        opacity: 0.97;
        pointer-events: none;
        z-index: 40;
        filter: drop-shadow(0 6px 18px rgba(201,162,39,0.35));
        transform: rotate(1.5deg);
    }
    @media (max-width: 900px) {
        .xinyu-dollar-corner { width: 132px; height: 132px; top: 62px; right: 12px; }
    }
    </style>
    """ + ("<div class='xinyu-dollar-corner'></div>" if _corner else "")

st.markdown(_load_style(), unsafe_allow_html=True)

NAME_MAP = {
    "NVDA": "英伟达 · AI算力芯片", "MU": "美光 · 存储芯片", "SPIR": "Spire · 卫星(AGI太空)",
    "AMD": "AMD · 芯片", "TSM": "台积电 · 半导体代工", "SMCI": "超微 · AI算力硬件",
    "AVGO": "博通 · 芯片/ASIC", "VRT": "Vertiv · AI电力/液冷", "CEG": "Constellation · 核电",
    "FCX": "Freeport · 铜", "LUNR": "Intuitive Machines · 登月", "RKLB": "Rocket Lab · 火箭",
}


# ---------------- 缓存包装 ----------------

@st.cache_data(ttl=300, show_spinner="拉取日线数据…")
def cached_daily(symbol, days):
    return dp.get_daily(symbol, days)


@st.cache_data(ttl=300, show_spinner="拉取指数数据…")
def cached_index(symbol, days):
    return dp.get_index_daily(symbol, days)


@st.cache_data(ttl=60, show_spinner=False)
def cached_quote(symbol):
    return dp.get_realtime_quote(symbol)


@st.cache_data(ttl=120, show_spinner="拉取分时数据…")
def cached_intraday(symbol):
    return dp.get_intraday(symbol)


@st.cache_data(ttl=300, show_spinner="拉取周线数据…")
def cached_weekly(symbol):
    return dp.get_weekly(symbol)


@st.cache_data(ttl=300, show_spinner="拉取月线数据…")
def cached_monthly(symbol):
    return dp.get_monthly(symbol)

@st.cache_data(ttl=600, show_spinner=False)
def cached_ai_berkshire(symbol, sector):
    return ab.run_analysis(symbol, sector=sector, out_root="reports/ai_berkshire")


# ---------------- 工具函数 ----------------

def _render_skill_workbench(skill_id):
    """通用 Skill 工作台：渲染 21 个 ai-berkshire Skill 的输入、运行、结果与报告（结果按 Skill 隔离）。"""
    meta = sc.SKILL_MAP.get(skill_id, {})
    needs = meta.get("needs", "symbol")
    res_key = "sc_result_%s" % skill_id
    st.markdown('<div class="ab-section-title">%s %s</div>' % (meta.get("icon", ""), meta.get("name", skill_id)), unsafe_allow_html=True)
    st.caption(meta.get("desc", ""))
    kw = {}
    if needs == "symbol":
        c1, c2 = st.columns([3.2, 1])
        with c1:
            sym_in = st.text_input("股票代码或公司名", key="sc_sym_%s" % skill_id, placeholder="如 NVDA / MU / PDD / TSLA / 美光")
        with c2:
            st.write("")
            st.caption("热门：NVDA · MU · TSLA · AAPL · AMZN")
        kw["symbol"] = sym_in.strip()
        kw["sector"] = dp.SECTOR_MAP.get(kw["symbol"].upper(), "美股科技/成长")
        go_key = "sc_go_symbol_%s" % skill_id
        if skill_id == "thesis-tracker":
            kw["thesis"] = st.text_area("核心投资论文（200 字以内，可留空）", key="sc_thesis_%s" % skill_id, height=110,
                                        placeholder="为什么买？赚什么钱？什么情况卖出？")
        if skill_id == "wechat-article":
            kw["topic"] = st.text_input("文章主题（可留空自动推断）", key="sc_topic_%s" % skill_id,
                                        placeholder="如：AI 算力 / 半导体存储")
    elif needs == "symbols":
        kw["symbols"] = [s.strip() for s in st.text_input(
            "股票代码（逗号分隔，如 NVDA,MU,AVGO,SMCI,AMD）", key="sc_syms_%s" % skill_id,
            placeholder="NVDA,MU,AVGO,SMCI,AMD").replace("，", ",").split(",") if s.strip()]
        go_key = "sc_go_symbols_%s" % skill_id
    elif needs == "holdings":
        kw["holdings"] = st.text_area("持仓明细（每行：代码,数量,成本价）", key="sc_hold_%s" % skill_id,
                                      placeholder="NVDA,100,120.5\nMU,200,95.0\nTSLA,50,180.0", height=130)
        go_key = "sc_go_hold_%s" % skill_id
    elif needs == "texts":
        c1, c2 = st.columns(2)
        kw["old_text"] = c1.text_area("旧论文 / 快照", key="sc_old_%s" % skill_id, height=170, placeholder="粘贴旧论文全文")
        kw["new_text"] = c2.text_area("新论文 / 当前", key="sc_new_%s" % skill_id, height=170, placeholder="粘贴新论文全文")
        go_key = "sc_go_texts_%s" % skill_id
    elif needs == "text":
        kw["name"] = st.text_input("公司名称", key="sc_name_%s" % skill_id, placeholder="如：某 AI 芯片初创公司")
        kw["desc"] = st.text_area("已知信息（业务 / 融资 / 团队）", key="sc_desc_%s" % skill_id, height=120)
        go_key = "sc_go_text_%s" % skill_id
    else:
        kw["symbol"] = st.text_input("股票代码", key="sc_sym2_%s" % skill_id)
        go_key = "sc_go_default_%s" % skill_id

    if st.button("运行分析", type="primary", key=go_key):
        try:
            with st.spinner("正在运行「%s」…（10-30 秒）" % meta.get("name", skill_id)):
                st.session_state[res_key] = sc.run_skill(skill_id, **kw)
        except Exception as ex:
            st.session_state[res_key] = {"ok": False, "skill_id": skill_id, "title": meta.get("name", skill_id),
                                         "verdict": None, "cards": [], "tables": [], "checks": [],
                                         "markdown": "运行失败：%s" % ex}

    res = st.session_state.get(res_key) if res_key in st.session_state else None
    if not res:
        st.caption("设置参数后点击「运行分析」。所有 Skill 的完整方法论可在下方展开查看（原文保留，不简化）。")
        return
    if not res.get("ok"):
        st.error(res.get("markdown") or "运行失败")
        return

    v = res.get("verdict")
    if v:
        st.markdown(
            "<div class='ab-verdict' style='border-color:%s'>"
            "<div class='ab-verdict-label' style='color:%s'>%s</div>"
            "<div class='ab-verdict-value' style='color:%s'>%s</div>"
            "<div class='ab-verdict-why'>%s</div></div>" % (v["color"], v["color"], res.get("title", ""), v["color"], v["label"], v["why"]),
            unsafe_allow_html=True)

    cards = res.get("cards") or []
    if cards:
        cols = st.columns(min(len(cards), 4))
        for i, c in enumerate(cards):
            with cols[i % len(cols)]:
                st.markdown("<div class='ab-metric'>"
                            "<div class='ab-metric-label'>%s</div>"
                            "<div class='ab-metric-value'>%s</div>"
                            "<div class='ab-metric-sub'>%s</div></div>" % (c.get("label", ""), c.get("value", ""), c.get("sub", "")),
                            unsafe_allow_html=True)

    for t in res.get("tables") or []:
        st.markdown('<div class="ab-section-title">%s</div>' % t.get("title", ""), unsafe_allow_html=True)
        rows = t.get("rows") or []
        if rows:
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    for chk in res.get("checks") or []:
        st.markdown('<div class="ab-section-title">%s</div>' % chk.get("title", ""), unsafe_allow_html=True)
        with st.container(border=True):
            for it in chk.get("items") or []:
                mark = "✅" if it.get("ok") is True else ("❌" if it.get("ok") is False else "⚠️ 人工确认")
                st.markdown("- %s **%s** — %s" % (mark, it.get("name", ""), it.get("note", "")))

    md_text = res.get("markdown") or ""
    if md_text:
        st.markdown('<div class="ab-section-title">报告生成与下载</div>', unsafe_allow_html=True)
        fname = "%s_%s.md" % (res.get("skill_id", "skill"), dt.datetime.now().strftime("%Y%m%d_%H%M"))
        st.download_button("⬇ 下载报告（Markdown）", data=md_text.encode("utf-8"), file_name=fname,
                           mime="text/markdown", key="sc_dl_%s" % skill_id)
        try:
            path = sc.save_report(res)
            st.caption("报告已保存至：%s" % path)
        except Exception:
            pass
        with st.expander("👀 报告预览"):
            st.markdown(md_text)

def sector_of(ticker):
    return dp.SECTOR_MAP.get(ticker.upper(), "未分类（请在 data_provider.SECTOR_MAP 补充）")


def name_of(ticker):
    return NAME_MAP.get(ticker.upper(), ticker.upper())


def kline_fig(df, ticker, period_label):
    """K线 + 成交量 + KDJ 三栏组合图（红涨绿跌）。"""
    fig = make_subplots(rows=4, cols=1, shared_xaxes=True, vertical_spacing=0.04,
                        row_heights=[0.52, 0.13, 0.21, 0.14])
    # 第1栏：K线 + 均线 + J值买卖点
    fig.add_trace(go.Candlestick(
        x=df.index, open=df["open"], high=df["high"], low=df["low"], close=df["close"],
        name="K线", increasing_line_color="#d92626", decreasing_line_color="#1f9d55",
        increasing_fillcolor="#d92626", decreasing_fillcolor="#1f9d55"), row=1, col=1)
    for ma, color, w in [("MA5", "#d4af37", 1.4), ("MA10", "#c0392b", 1.1),
                         ("MA20", "#b9770e", 1.1), ("MA60", "#95a5a6", 1.0)]:
        if ma in df.columns and df[ma].notna().any():
            fig.add_trace(go.Scatter(x=df.index, y=df[ma], name=ma,
                                     line=dict(color=color, width=w)), row=1, col=1)


    # KDJ 金叉/死叉买卖点标记（做多/做空，低位金叉/高位死叉信号更强）
    _cross_pts = find_kdj_cross_signals(df)
    _legend_shown = {"golden": False, "death": False}
    for _date, _kind, _zone, _strength, _label in _cross_pts:
        if _date < df.index[-min(len(df), 120)]:
            continue
        _k0, _d0, _j0 = float(df.loc[_date, "K"]), float(df.loc[_date, "D"]), float(df.loc[_date, "J"])
        if _kind == "golden":
            _y = float(df.loc[_date, "low"]) * 0.98
            _color = "#1f9d55" if _zone == "low" else ("#d4af37" if _zone == "mid" else "#b7950b")
            _size = 13 if _zone == "low" else 10
        else:
            _y = float(df.loc[_date, "high"]) * 1.02
            _color = "#c0392b" if _zone == "high" else ("#e67e22" if _zone == "mid" else "#b9770e")
            _size = 13 if _zone == "high" else 10
        fig.add_trace(go.Scatter(
            x=[_date], y=[_y], mode="markers",
            marker=dict(symbol="triangle-up" if _kind == "golden" else "triangle-down",
                        size=_size, color=_color, line=dict(width=1, color="#5c2e2e")),
            name="KDJ金叉(做多)" if _kind == "golden" else "KDJ死叉(做空)",
            showlegend=not _legend_shown[_kind],
            hovertemplate="%{x}<br><b>%{customdata[0]}</b> (%{customdata[1]})<br>K=%{customdata[2]:.1f} D=%{customdata[3]:.1f} J=%{customdata[4]:.1f}<extra></extra>",
            customdata=[[_date.strftime("%Y-%m-%d"), _label, _k0, _d0, _j0]],
        ), row=1, col=1)
        # KDJ 副图同时标记交叉点（小圆点）
        fig.add_trace(go.Scatter(
            x=[_date], y=[_d0], mode="markers",
            marker=dict(symbol="circle", size=7, color=_color, line=dict(width=1, color="#5c2e2e")),
            name="KDJ金叉" if _kind == "golden" else "KDJ死叉", showlegend=False,
            hovertemplate="%{x}<br>%{customdata[0]} (%{customdata[1]})<extra></extra>",
            customdata=[[_label, _strength]],
        ), row=3, col=1)
        _legend_shown[_kind] = True
    # 第2栏：成交量
    vol_colors = ["#d92626" if c >= o else "#1f9d55" for c, o in zip(df["close"], df["open"])]
    fig.add_trace(go.Bar(x=df.index, y=df["volume"], marker_color=vol_colors, name="成交量"),
                  row=2, col=1)
    # 第3栏：KDJ
    fig.add_trace(go.Scatter(x=df.index, y=df["K"], name="K", line=dict(color="#c0392b", width=1.2)),
                  row=3, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df["D"], name="D", line=dict(color="#1f6fb2", width=1.2)),
                  row=3, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df["J"], name="J", line=dict(color="#c9a227", width=1.7)),
                  row=3, col=1)
    fig.add_hline(y=80, line_dash="dot", line_color="rgba(139,26,26,0.45)",
                  row=3, col=1, annotation_text="超买80", annotation_font_color="#8b1a1a")
    fig.add_hline(y=20, line_dash="dot", line_color="rgba(31,111,178,0.45)",
                  row=3, col=1, annotation_text="超卖20", annotation_font_color="#1f6fb2")
    fig.add_hline(y=100, line_dash="dot", line_color="rgba(139,26,26,0.25)", row=3, col=1)
    fig.add_hline(y=0, line_dash="dot", line_color="rgba(31,111,178,0.25)", row=3, col=1)
    # KDJ 纵轴固定 -10~110，给超出常规范围（J<0 / J>100）的线留出参考空间
    fig.update_yaxes(range=[-10, 110], row=3, col=1)
    # 第4栏：MACD（DIF / DEA / 柱）
    macd_colors = ["#d92626" if v >= 0 else "#1f9d55" for v in df["MACD"]]
    fig.add_trace(go.Bar(x=df.index, y=df["MACD"], marker_color=macd_colors, name="MACD柱"),
                  row=4, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df["DIF"], name="DIF",
                             line=dict(color="#c0392b", width=1.4)), row=4, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df["DEA"], name="DEA",
                             line=dict(color="#1f6fb2", width=1.3)), row=4, col=1)
    fig.add_hline(y=0, line_dash="dot", line_color="rgba(139,26,26,0.4)", row=4, col=1,
                  annotation_text="零轴", annotation_font_color="#8b1a1a")
    fig.update_layout(
        title=f"{ticker} · {name_of(ticker)} · {period_label}（红涨绿跌，◆KDJ金叉做多/死叉做空）",
        height=600, xaxis_rangeslider_visible=False,
        margin=dict(l=10, r=10, t=50, b=10), legend=dict(orientation="h", y=1.06),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#5c2e2e"))
    fig.update_xaxes(gridcolor='#f0e0d0')
    fig.update_yaxes(gridcolor='#f0e0d0')
    return fig


def temp_gauge_fig(temp, index_label="QQQ 纳斯达克100"):
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=temp["temp"],
        number={"suffix": "°C", "font": {"color": temp["color"], "size": 44}},
        title={"text": f"市场温度 · {index_label}", "font": {"color": "#8b1a1a"}},
        gauge={
            "axis": {"range": [0, 100], "tickcolor": "#b8860b"},
            "bar": {"color": temp["color"]},
            "steps": [
                {"range": [0, 25], "color": "#fdf0ea"},
                {"range": [25, 40], "color": "#fbe3d5"},
                {"range": [40, 65], "color": "#f6e7c8"},
                {"range": [65, 80], "color": "#f7d9b8"},
                {"range": [80, 100], "color": "#f3c3c0"},
            ],
            "threshold": {"line": {"color": "#8b1a1a", "width": 3}, "value": temp["temp"]},
        }))
    fig.update_layout(height=260, margin=dict(l=30, r=30, t=40, b=10),
                      paper_bgcolor="rgba(0,0,0,0)")
    return fig


def radar_fig(score5):
    dims = ["赛道", "成长", "估值", "风险", "趋势"]
    fig = go.Figure(go.Scatterpolar(
        r=[score5[d] for d in dims], theta=dims, fill="toself",
        line=dict(color="#c9a227", width=2.5), marker=dict(size=6, color="#c9a227")))
    fig.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 100], gridcolor="#e8d5c8"),
                                 bgcolor="rgba(0,0,0,0)"),
                      title="五维评分雷达", height=330, margin=dict(l=40, r=40, t=45, b=10),
                      paper_bgcolor="rgba(0,0,0,0)", font=dict(color="#5c2e2e"))
    return fig


def temp_history_fig(series):
    fig = go.Figure(go.Scatter(x=series.index, y=series.values, mode="lines",
                               line=dict(color="#c9a227", width=2), name="温度"))
    fig.add_hline(y=65, line_dash="dot", line_color="#d4af37", annotation_text="偏热 65°")
    fig.add_hline(y=40, line_dash="dot", line_color="#8b1a1a", annotation_text="偏冷 40°")
    fig.update_layout(title="市场温度历史（近90日）", height=240,
                      margin=dict(l=10, r=10, t=40, b=10), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(color="#5c2e2e"))
    fig.update_xaxes(gridcolor='#f0e0d0')
    fig.update_yaxes(gridcolor='#f0e0d0')
    return fig


def matrix_html(qt):
    cells = {
        ("S/A", "好时机"): ("重点·分批建仓", "#27ae60", "white"),
        ("S/A", "中性"): ("关注·小仓试", "#2ecc71", "black"),
        ("S/A", "时机差"): ("观察·等回调", "#e67e22", "white"),
        ("B", "好时机"): ("波段·轻仓", "#16a085", "white"),
        ("B", "中性"): ("观察", "#3498db", "white"),
        ("B", "时机差"): ("回避", "#7f8c8d", "white"),
        ("C", "好时机"): ("仅交易·严止损", "#d35400", "white"),
        ("C", "中性"): ("回避", "#95a5a6", "white"),
        ("C", "时机差"): ("回避", "#7f8c8d", "white"),
    }
    rows = []
    for q in ["S/A", "B", "C"]:
        tds = []
        for t in ["好时机", "中性", "时机差"]:
            text, bg, fg = cells[(q, t)]
            highlight = " style='outline:3px solid #c9a227;'" if (q == qt["质量"] and t == qt["时机"]) else ""
            tds.append(f"<td align='center' style='background:{bg};color:{fg};padding:10px;font-weight:600'{highlight}>{text}</td>")
        rows.append("<tr><td style='padding:10px;font-weight:700'>" + q + "</td>" + "".join(tds) + "</tr>")
    head = "<tr><td></td><td align='center'><b>好时机</b></td><td align='center'><b>中性</b></td><td align='center'><b>时机差</b></td></tr>"
    return (f"<table style='width:100%;border-collapse:collapse;color:#5c2e2e'>{head}{''.join(rows)}</table>"
            f"<p style='color:#aaa;font-size:12px'>高亮格 = 当前落点：把「好公司还要等好价格才出手」可视化为二维表</p>")


# ---------------- 侧边栏 ----------------

with st.sidebar:
    st.image("assets/usd_card.png", width="stretch")
    st.markdown("### 🎯 标的与设置")
    if "ticker" not in st.session_state:
        st.session_state.ticker = "NVDA"
    ticker_input = st.text_input("输入美股代码", value=st.session_state.ticker,
                                 placeholder="如 NVDA / MU / SPIR").strip().upper()
    if ticker_input:
        st.session_state.ticker = ticker_input

    st.markdown("**观察列表（点击切换）**")
    for sym, label in dp.WATCHLIST:
        if st.button(f"{sym} · {label.split('·')[-1].strip()}", key=f"wl_{sym}", width="stretch"):
            st.session_state.ticker = sym
            st.rerun()

    st.markdown("---")
    index_sym = st.selectbox("大盘指数（市场温度/大势判断）",
                             list(dp.INDEX_CHOICES.keys()), index=0,
                             format_func=lambda s: f"{s} · {dp.INDEX_CHOICES[s]}")
    st.caption("主指数：QQQ 纳斯达克100（科技大盘）")
    cost_input = st.number_input("成本价（用于 3221 卖出进度）", min_value=0.0,
                                 value=0.0, step=1.0, format="%.2f")
    if st.button("🔄 刷新数据", width="stretch"):
        st.cache_data.clear()
        st.rerun()
    st.markdown("---")
    st.caption("数据源：akshare(新浪) / yfinance / Finnhub(可选 Key)")
    st.caption("仅决策辅助，不构成投资建议")

# ---------------- 主区域 ----------------

TICKER = st.session_state.ticker
NAME = name_of(TICKER)
SECTOR = sector_of(TICKER)

st.markdown(f"# 🛡️ 鑫煜投资量化对冲交易系统", unsafe_allow_html=True)
st.caption("本站已对接股票行情数据源，部分结果需等待几秒才能呈现 · 五步交易法决策漏斗 · 实时数据")

tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs(["📊 决策总览", "🧭 五维评分", "📡 战法信号与数据", "⚡ 超短线战法", "📚 大师智慧", "⚖️ 做空体系", "🦅 AI 巴菲特"])

df = cached_daily(TICKER, 250)
idx_df = cached_index(index_sym, 120)
quote = cached_quote(TICKER)

if df is None or df.empty:
    st.error(f"❌ 无法获取 {TICKER} 日线数据（网络或数据源限制）。可稍后刷新，或检查代理。")
    st.stop()

d = add_indicators(df)
idx_d = add_indicators(idx_df)
signals = signal_checks(d)
temp = market_temperature(idx_d)
score5 = five_dim_score(d, SECTOR)
qt = quality_x_timing(score5, signals, temp)
last = d.iloc[-1]

# ---------- Tab 1：决策总览 ----------
with tab1:
    period = st.segmented_control("K线周期", ["分时", "日线", "周线", "月线"], default="日线", key="period")
    if period == "分时":
        chart_df = cached_intraday(TICKER)
        if chart_df is None or len(chart_df) < 10:
            st.info("分时数据暂不可用（数据源限制），已自动显示日线")
            chart_df = d.tail(120)
        else:
            chart_df = add_indicators(chart_df)
    elif period == "周线":
        chart_df = add_indicators(cached_weekly(TICKER))
    elif period == "月线":
        chart_df = add_indicators(cached_monthly(TICKER))
    else:
        chart_df = d.tail(120)

    c1, c2, c3 = st.columns([1.1, 2.2, 1.0])
    with c1:
        st.plotly_chart(temp_gauge_fig(temp, f"{index_sym} · {dp.INDEX_CHOICES[index_sym].split(chr(40))[0]}"), key="gauge", width="stretch")
        if quote:
            chg = quote.get("change_pct")
            chg_txt = f"{chg:+.2f}%" if chg is not None else "--"
            st.metric("实时报价（尽力而为）", f"${quote['price']:.2f}", chg_txt)
        st.caption(f"温度档：{temp['label']} · RSI {temp['rsi']} · 60日位置 {temp['pos60']}%")
    with c2:
        st.plotly_chart(kline_fig(chart_df, TICKER, period), key="kline", width="stretch")
    with c3:
        st.markdown(f"### {TICKER}")
        st.markdown(f"**{NAME}**")
        st.markdown(f"赛道：**{SECTOR}**")
        st.markdown(f"最新收盘：**${last['close']:.2f}**（{d.index[-1].strftime('%Y-%m-%d')}）")
        st.markdown(f"质量档：**{score5['质量档']}**（综合 {score5['综合']}）")
        st.markdown(f"矩阵结论：<span style='color:{qt['颜色']};font-weight:700'>**{qt['结论']}**</span>", unsafe_allow_html=True)
        st.markdown(f"KDJ J值：**{signals['kdj']['J值']}**（{signals['kdj']['状态']}）")
        st.markdown(f"KDJ 金叉/死叉：**{signals['kdj_cross']['当前状态']}**")
        _mk = signals.get("macd_kdj", {})
        st.markdown(f"MACD+KDJ 共振：**{_mk.get('信号', '—')}**")
        st.markdown(f"偏离MA5：**{signals['ma5']['偏离MA5']}**")
        st.markdown("---")
        st.markdown("### 🎯 3221 卖出进度")
        if cost_input > 0:
            plan = sell_plan_3221(cost_input, last["close"])
            if plan:
                st.progress(min(1.0, plan["gain_pct"] / 100), text=f"当前浮盈 {plan['gain_pct']:+.1f}%")
                for _th, pct, label in plan["done"]:
                    st.markdown(f"✅ {label}")
                for _th, pct, label in plan["pending"]:
                    st.markdown(f"⬜ {label}")
        else:
            st.caption("在左侧输入成本价后显示分批卖出进度")
    st.divider()
    st.markdown(build_decision_card(TICKER, NAME, SECTOR, d, signals, score5, temp, qt,
                                    idx_d, f"{index_sym}({dp.INDEX_CHOICES[index_sym]})", cost_input or None, quote),
                unsafe_allow_html=False)

# ---------- Tab 2：五维评分 ----------
with tab2:
    col1, col2 = st.columns([1.2, 1.0])
    with col1:
        st.plotly_chart(radar_fig(score5), key="radar", width="stretch")
        st.plotly_chart(temp_history_fig(temperature_history(idx_d)), key="temphist", width="stretch")
    with col2:
        st.markdown("### 五维评分明细")
        for k in ["赛道", "成长", "估值", "风险", "趋势"]:
            v = score5[k]
            color = "#27ae60" if v >= 75 else ("#e67e22" if v >= 60 else "#e74c3c")
            st.markdown(f"**{k}**　<span style='color:{color};font-size:20px;font-weight:700'>{v}</span>/100", unsafe_allow_html=True)
            st.progress(v / 100)
        st.markdown("### 质量 × 时机矩阵")
        st.markdown(matrix_html(qt), unsafe_allow_html=True)
        st.markdown("### 当前落点解读")
        st.markdown(f"- **质量档**：{qt['质量']} → 来自五维综合 {score5['综合']}（{score5['质量档']}）")
        st.markdown(f"- **时机档**：{qt['时机']} → 来自 KDJ J={signals['kdj']['J值']} + 市场温度 {temp['temp']}°C")
        st.markdown(f"- **结论**：{qt['结论']}")

# ---------- Tab 3：战法信号与数据 ----------
with tab3:
    st.markdown("### 📋 战法信号检查（美股波段战法系统）")
    rows = []
    for key, title in [("macd_kdj", "MACD+KDJ 双指标共振"), ("kdj_cross", "KDJ 金叉/死叉"), ("kdj", "KDJ 战法"), ("ma5", "五日线纪律"),
                       ("volume", "量能确认"), ("ma", "均线状态"), ("cycle", "分歧周期"), ("range60", "60日区间")]:
        info = signals[key]
        for k, v in info.items():
            rows.append({"检查项": f"{title} · {k}", "值": str(v)})
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    st.markdown("### 最近交易日明细")
    show = d.tail(15)[["open", "high", "low", "close", "volume", "MA5", "MA20", "J", "RSI", "DIF", "DEA", "MACD", "Dev5", "VR3"]]
    show = show.round(2)
    st.dataframe(show.sort_index(ascending=False), width="stretch")

    st.markdown("### 数据源与说明")
    st.caption("""
- 日线：akshare(新浪美股，前复权)；失败时自动切 yfinance
- 实时报价：优先 Finnhub（设置环境变量 FINNHUB_API_KEY），否则 yfinance 分钟线最后一根（尽力而为）
- 市场温度：指数 RSI 50% + 相对 MA20 30% + 60日区间位置 20% 合成
- 本工具为人工决策辅助，所有结论仅供参考
""")
# ---------- Tab 4：超短线战法 ----------
with tab4:
    st.markdown("### ⚡ 超短线战法（看大盘做超短 · 只做最强票）")
    st.caption("总纲：大盘分析 → 确定形态(V/W/M) → 选品种 → 定仓位 → 执行 → 止盈/止损 · 超短不是赌博，看大盘决定胜率赔率")

    env = stm.index_environment(idx_d)
    intraday = cached_intraday(TICKER)
    pat = stm.detect_intraday_pattern(intraday)

    c1, c2 = st.columns([1.0, 1.5])
    with c1:
        st.markdown("### ① 大盘分析（核心中的核心）")
        if env["可用"]:
            ec = env["颜色"]
            st.markdown(f"<div style='background:#fdf0ea;border:2px solid {ec};border-radius:12px;padding:14px;text-align:center'>"
                        f"<div style='font-size:38px;font-weight:800;color:{ec}'>{env['等级']}</div>"
                        f"<div style='font-size:15px;color:{ec}'>大盘环境 {env['分数']}/100 · 超短线只看大盘，不看板块赛道</div></div>",
                        unsafe_allow_html=True)
            st.markdown(f"**结论**：{env['结论']}")
            for n_ in env["notes"]:
                st.markdown(f"- {n_}")
            st.markdown(f"- {index_sym} 今日 {env['ret_1d']:+.2f}% · 近5日 {env['ret_5d']:+.2f}% · 连续下跌 {env['streak_down']} 天")
        else:
            st.warning(env["结论"])
    with c2:
        st.markdown("### ② 分时形态（V / W / M）")
        if pat:
            pc = pat["颜色"]
            st.markdown(f"<div style='background:#fdf0ea;border:2px solid {pc};border-radius:12px;padding:14px;text-align:center'>"
                        f"<div style='font-size:34px;font-weight:800;color:{pc}'>{pat['形态']} {pat['星级']}</div>"
                        f"<div style='font-size:15px;color:{pc}'>胜率参考 {pat['胜率']} · {pat['操作']}</div></div>",
                        unsafe_allow_html=True)
            st.markdown(f"**检测窗口**：{pat['window']}")
            st.markdown(f"**关键数据**：{pat['params']}")
        else:
            st.info("分时数据暂不可用（数据源限制）→ 形态判断需盘中 1 分钟数据；可先按日线战法执行")
        st.dataframe(pd.DataFrame(stm.PATTERN_REF), width="stretch", hide_index=True)
        st.caption("开盘 5-9 分钟即可判断全天涨跌；美股最佳窗口：开盘后 3-15 分钟")

    st.divider()
    st.markdown("### ③ 选品种（五个最原则）")
    five = stm.five_most_auto(signals, d, SECTOR)
    st.dataframe(pd.DataFrame(five["items"]), width="stretch", hide_index=True)
    if five["strong5"]:
        st.success(f"近5日强势 {five['ret5']:+.1f}% + 放量 → 符合「最强」筛选雏形")
    else:
        st.warning(f"近5日偏弱 {five['ret5']:+.1f}% → 需人工确认是否为龙头 / 热门题材")
    st.caption("禁选：冷门股、低成交量股、下跌通道股 · 筛选范围：只看市场最强 30 只")

    st.divider()
    st.markdown("### ④ 仓位管理（单笔 ≤ 总资金 5%）")
    capital = st.number_input("输入总资金（USD）", min_value=0.0, value=100000.0, step=10000.0, format="%.0f", key="st_capital")
    pos = stm.position_plan(capital)
    if pos:
        c3, c4 = st.columns(2)
        with c3:
            st.metric("单笔上限（5%）", f"${pos['cap5']:,.0f}")
        with c4:
            st.metric("保守参考（3%）", f"${pos['cap3']:,.0f}")
        st.caption("示例：10万 → 3000/笔（3%）| 100万 → 3万/笔（3%）· 超短途中不加仓")

    st.divider()
    st.markdown("### ⑤ 止盈 / 止损纪律")
    st_ex = stm.exit_plan(cost_input, last["close"])
    if st_ex:
        c5, c6 = st.columns(2)
        with c5:
            st.markdown(f"**止盈阶梯（当前浮盈 {st_ex['chg']:+.2f}%）**")
            for th, label in st_ex["tp"]:
                mark = "✅" if th <= st_ex["chg"] else "⬜"
                st.markdown(f"{mark} 涨 {th}% → {label}")
            st.markdown("**时间止损**：T+3 未兑现退出 · T+5 强制退出（禁止超短变套牢）")
        with c6:
            st.markdown(f"**止损线（成本价 {cost_input:.2f}）**")
            st.markdown(f"- 强制价格止损：**${st_ex['sl_hard']:.2f}**（-1.5%，无条件走人）")
            st.markdown(f"- 极限止损：**${st_ex['sl_max']:.2f}**（-3.0%，最多）")
            st.markdown(f"- 现价 {last['close']:.2f}，距强制止损线 {st_ex['dist_hard']:+.2f}%")
            st.markdown("- 逻辑止损：财报不及预期 / 订单取消 / 行业变化 → 立即出")
    else:
        st.caption("在左侧输入成本价后，自动计算止盈阶梯与止损线")

    st.divider()
    st.markdown("### ⑥ 出场周期体系（T+0 / T+1 / T+3 / T+5）")
    st.dataframe(pd.DataFrame(stm.EXIT_CYCLE), width="stretch", hide_index=True)
    st.markdown("### ⑦ 最佳操作环境")
    for e_ in stm.BEST_ENV:
        st.markdown(f"- {e_}")

    st.divider()
    st.markdown("### 🎯 超短线综合结论")
    concl = stm.overall_conclusion(env, pat)
    st.markdown(f"<div style='background:#fdf0ea;border:1px solid #e8c9a8;border-radius:10px;padding:12px'>{concl}</div>",
                unsafe_allow_html=True)

    with st.expander("📖 讲师交易哲学金句（纪律内核）"):
        for q in stm.PHILOSOPHY:
            st.markdown(f"- {q}")
        st.caption("风险提示：本战法基于直播语音转写整理，个股均为案例演示非推荐；盈亏自负，决策由用户人工执行")

    st.divider()
    st.markdown(stm.build_shortterm_card(TICKER, NAME, env, pat, five, pos, st_ex,
                                         f"{index_sym}({dp.INDEX_CHOICES[index_sym]})", last["close"]),
                unsafe_allow_html=False)

# ---------- Tab 5：大师智慧 ----------
with tab5:
    mc = mi.master_checklist(signals, score5, temp, qt, d, idx_d)
    st.markdown("### 🧠 大师观点 · 实时核对（六本经典提炼）")
    colA, colB, colC = st.columns(3)
    with colA:
        st.markdown("**市场先生情绪**（格雷厄姆 / 马克斯）")
        st.markdown(f"<div style='background:#fdf0ea;border-radius:8px;padding:10px;border:1px solid #e8c9a8'>{mc['市场先生']}</div>", unsafe_allow_html=True)
        st.markdown("**宏观周期位置**（达利欧）")
        st.markdown(mc["周期位置"])
    with colB:
        st.markdown("**公司类型**（林奇）")
        st.markdown(mc["公司类型"])
        st.markdown("**安全边际**（格雷厄姆）")
        st.markdown(mc["安全边际"])
    with colC:
        st.markdown("**赚什么钱**（巴菲特）")
        st.markdown(mc["赚钱来源"])
        st.markdown("**芒格逆向检查**")
        st.markdown(f"违规/提示 <b>{mc['芒格违规数']}</b> 项（详见下方清单）", unsafe_allow_html=True)

    st.divider()
    st.markdown("### 芒格逆向检查清单（反过来想：先防亏）")
    inv, _v = mi.munger_inversion_checks(signals, qt, temp, score5)
    st.dataframe(pd.DataFrame(inv, columns=["检查项", "当前状态", "判定"]), width="stretch", hide_index=True)

    st.markdown("### 第二层思维三问（马克斯：共识之外再想一层）")
    for q, a in mc["第二层思维"]:
        st.markdown(f"- **{q}** → {a}")

    st.markdown("### 六本经典 · 精华速览（决策逻辑参考）")
    for book in mi.BOOKS:
        with st.expander(f"📖 {book['title']} · {book['author']} —— {book['core']}"):
            for pt in book["essence"]:
                st.markdown(f"- {pt}")
            st.markdown(f"**→ 对应系统指标**：{'、'.join(book['indicators'])}")
# ---------- Tab 6：做空体系 ----------
with tab6:
    st.markdown("### ⚖️ 做空决策体系（与做多系统对冲）")
    st.caption("核心方法：对立统一——从做多逻辑反向推导做空逻辑；共性=纪律与情绪利用，镜像=指标反向，矛盾=风险特征相反，个性=逼空/借券/事件驱动")

    sig_short = ss.short_technical_signals(signals, d, temp)
    tech_score = ss.short_technical_score(sig_short)
    event_choice = st.selectbox("当前宏观/事件状态（做空催化剂）", list(ss.EVENT_CHOICES.keys()))
    macro = ss.macro_score(event_choice, temp)
    fund = ss.fundamental_short_score(score5)
    comp = ss.short_composite(tech_score, macro, fund)
    rating, rating_color = ss.short_rating(comp)

    c1, c2 = st.columns([1.0, 1.6])
    with c1:
        st.markdown("### 做空综合评分")
        st.markdown(f"<div style='background:#fdf0ea;border:2px solid {rating_color};border-radius:12px;padding:16px;text-align:center'>"
                    f"<div style='font-size:44px;font-weight:800;color:{rating_color}'>{comp}</div>"
                    f"<div style='font-size:16px;color:{rating_color}'>{rating[0]}</div></div>", unsafe_allow_html=True)
        st.markdown(f"- 技术分：**{tech_score}**（40%，镜像做多战法）")
        st.markdown(f"- 宏观/事件分：**{macro}**（30%，事件强度+大盘温度）")
        st.markdown(f"- 基本面分：**{fund}**（30%，估值/趋势/成长反向）")
        st.progress(comp / 100)
    with c2:
        st.markdown("### 对立统一对照表（做多 ↔ 做空）")
        st.dataframe(pd.DataFrame(ss.LONG_SHORT_MATRIX), width="stretch", hide_index=True)

    st.divider()
    st.markdown("### 📡 做空技术信号（当前数据）")
    rows = []
    for key, title in [("kdj_short", "反向KDJ逼空"), ("ma5_short", "反向五日线"), ("ma_short", "均线空头"),
                       ("volume_short", "量价背离"), ("position", "位置配合")]:
        for k, v in sig_short[key].items():
            rows.append({"信号": f"{title} · {k}", "值": str(v)})
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    st.markdown("### 🛡️ 做空风控清单（逐项人工确认）")
    risk_rows = [{"检查项": r[0], "当前/规则": r[1], "备注": r[2]} for r in ss.short_risk_checks(sig_short, d, score5)]
    st.dataframe(pd.DataFrame(risk_rows), width="stretch", hide_index=True)

    st.markdown("### ⚡ 宏观 / 事件驱动做空（催化剂清单）")
    ev_rows = [{"事件": e[0], "逻辑": e[1], "权重": e[2]} for e in ss.MACRO_EVENTS]
    st.dataframe(pd.DataFrame(ev_rows), width="stretch", hide_index=True)

    st.divider()
    st.markdown(ss.build_short_card(TICKER, NAME, SECTOR, d, sig_short, tech_score, macro, fund, comp,
                                    rating, f"{index_sym}({dp.INDEX_CHOICES[index_sym]})", temp, event_choice, quote),
                unsafe_allow_html=False)

# ---------- Tab 7：AI 巴菲特 ----------
with tab7:
    st.markdown("""
    <style>
    .ab-hero, .ab-card, .ab-metric, .ab-verdict, .ab-section-title, .ab-note {
        font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Helvetica Neue", "PingFang SC", "Microsoft YaHei", sans-serif;
    }
    .ab-hero { display: flex; align-items: flex-end; justify-content: space-between; gap: 18px; padding: 4px 2px 2px 2px; }
    .ab-hero-left { min-width: 0; }
    .ab-hero-title { font-size: 36px; font-weight: 700; letter-spacing: -0.6px; color: #1d1d1f; line-height: 1.15; }
    .ab-hero-sub { font-size: 15px; color: #86868b; margin-top: 8px; line-height: 1.5; }
    .ab-us-tag { display: inline-flex; align-items: center; gap: 6px; margin-top: 12px; font-size: 12px; font-weight: 600;
      color: #3c3b6e; background: #eef0f8; border-radius: 999px; padding: 5px 14px; letter-spacing: 0.4px; }
    .ab-flag { width: 62px; height: 39px; border-radius: 6px; overflow: hidden; position: relative; flex: none;
      background: repeating-linear-gradient(to bottom, #b22234 0px, #b22234 3px, #ffffff 3px, #ffffff 6px);
      box-shadow: 0 2px 8px rgba(0,0,0,0.22); }
    .ab-flag::before { content: ""; position: absolute; left: 0; top: 0; width: 30px; height: 21px; background: #3c3b6e; }
    .ab-flag::after { content: "★"; position: absolute; left: 0; top: 0; width: 30px; height: 21px; color: #ffffff;
      font-size: 8px; line-height: 8px; display: flex; align-items: center; justify-content: center; }
    .ab-totem-row { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin: 20px 0 6px 0; }
    .ab-totem { background: #ffffff; border-radius: 20px; padding: 18px 16px; box-shadow: 0 1px 2px rgba(0,0,0,0.04), 0 10px 30px rgba(0,0,0,0.06);
      border: 1px solid rgba(0,0,0,0.05); text-align: center; }
    .ab-totem-icon { width: 60px; height: 60px; margin: 0 auto 10px auto; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 32px; }
    .ab-totem-name { font-size: 15px; font-weight: 700; color: #1d1d1f; }
    .ab-totem-role { font-size: 11px; color: #86868b; margin-top: 3px; letter-spacing: 2px; font-weight: 600; }
    .ab-totem-desc { font-size: 12px; color: #515154; margin-top: 8px; line-height: 1.55; }
    .ab-card { background: #ffffff; border-radius: 20px; padding: 18px 20px; box-shadow: 0 1px 2px rgba(0,0,0,0.04), 0 10px 30px rgba(0,0,0,0.06); border: 1px solid rgba(0,0,0,0.05); }
    .ab-card-title { font-size: 14px; font-weight: 600; color: #1d1d1f; margin-bottom: 8px; letter-spacing: 0.2px; }
    .ab-verdict { border-radius: 24px; padding: 26px 22px; text-align: center; background: #ffffff; border: 2px solid; box-shadow: 0 1px 2px rgba(0,0,0,0.04), 0 14px 40px rgba(0,0,0,0.08); }
    .ab-verdict-label { font-size: 12px; color: #86868b; letter-spacing: 3px; font-weight: 600; }
    .ab-verdict-value { font-size: 44px; font-weight: 800; margin: 8px 0 4px 0; letter-spacing: -1px; }
    .ab-verdict-why { font-size: 14px; color: #515154; max-width: 680px; margin: 0 auto; line-height: 1.6; }
    .ab-metric { background: #ffffff; border-radius: 18px; padding: 14px 16px; box-shadow: 0 1px 2px rgba(0,0,0,0.04), 0 8px 24px rgba(0,0,0,0.05); }
    .ab-metric-label { font-size: 12px; color: #86868b; }
    .ab-metric-value { font-size: 24px; font-weight: 700; color: #1d1d1f; margin-top: 3px; letter-spacing: -0.3px; }
    .ab-metric-sub { font-size: 11px; color: #86868b; margin-top: 2px; }
    .ab-section-title { font-size: 22px; font-weight: 700; color: #1d1d1f; letter-spacing: -0.4px; margin: 26px 0 4px 0; }
    .ab-note { font-size: 12px; color: #86868b; }
    </style>
    """, unsafe_allow_html=True)

    st.markdown("""
    <div class="ab-hero">
      <div class="ab-hero-left">
        <div class="ab-hero-title">AI 巴菲特 · Skill 工作台</div>
        <div class="ab-hero-sub">ai-berkshire 21 个 Skill 完整集成：六关清单 / 四大师 / 财报精读 / 去劣筛选 / 行业漏斗 / 瓶颈猎手 / 组合管理 / 论文追踪 / 报告生成 —— 完整方法论可展开查看</div>
        <div class="ab-us-tag">🇺🇸 US EQUITIES · 美股 + 美股上市中概股 · 排除港股 / A 股市场</div>
      </div>
      <div class="ab-flag" title="United States"></div>
    </div>
    <div class="ab-totem-row">
      <div class="ab-totem">
        <div class="ab-totem-icon" style="background:#eef0f8;">🦅</div>
        <div class="ab-totem-name">鹰</div>
        <div class="ab-totem-role">MACRO VISION · 宏观视野</div>
        <div class="ab-totem-desc">先看大事再看个股——鹰击长空，俯瞰大盘与行业主线，看大事赚大钱</div>
      </div>
      <div class="ab-totem">
        <div class="ab-totem-icon" style="background:#fdf3e0;">🐂</div>
        <div class="ab-totem-name">牛</div>
        <div class="ab-totem-role">BULL POWER · 多头力量</div>
        <div class="ab-totem-desc">只做最强赛道里的最强龙头，低点买入、让利润奔跑，牛股带内持有</div>
      </div>
      <div class="ab-totem">
        <div class="ab-totem-icon" style="background:#e6f4ec;">🐊</div>
        <div class="ab-totem-name">鳄</div>
        <div class="ab-totem-role">PATIENCE · 耐心伏击</div>
        <div class="ab-totem-desc">鳄鱼法则——安全边际内等待最佳时机，出手一击致命，绝不变套牢</div>
      </div>
    </div>
    """, unsafe_allow_html=True)

    skill_opts = [s["id"] for s in sc.SKILLS]

    def _fmt_skill(sid):
        s = sc.SKILL_MAP[sid]
        return "%s  [%s] %s" % (s["icon"], s["group"], s["name"])

    sel_skill = st.selectbox("🧩 Skill 工作台（21 个 Skill 完整集成 · 方法论原文可展开）", skill_opts,
                             format_func=_fmt_skill, key="sc_sel")

    if sel_skill == "investment-checklist":
        ab_col_in, ab_col_btn = st.columns([3.4, 1])
        with ab_col_in:
            ab_query = st.text_input("输入股票代码或公司名", placeholder="如 NVDA / MU / TSLA / 特斯拉 / 美光", label_visibility="collapsed")
        with ab_col_btn:
            st.write("")
            ab_go = st.button("开始分析", type="primary", width="stretch", key="ab_go")
        st.caption("热门标的：")
        ab_chips = ["NVDA", "MU", "TSLA", "AAPL", "MSFT", "AMZN"]
        cols = st.columns(len(ab_chips))
        for col, chip in zip(cols, ab_chips):
            with col:
                if st.button(chip, key="ab_chip_%s" % chip, width="stretch"):
                    ab_query = chip
                    ab_go = True

        if ab_query and ab_go:
            sym = ab.resolve_symbol(ab_query)
            blocked = ab.is_blocked_market(sym)
            if blocked:
                st.error("本系统目前专注美股，暂不支持：%s（%s）" % (sym, blocked))
            else:
                sector = dp.SECTOR_MAP.get(sym, "美股科技/成长（行业待补充）")
                name = NAME_MAP.get(sym, sym)
                with st.spinner("正在拉取财务数据并运行价值投资分析…（约 10-20 秒）"):
                    try:
                        st.session_state["ab_result"] = cached_ai_berkshire(sym, sector)
                        st.session_state["ab_meta"] = {"symbol": sym, "sector": sector, "name": name}
                    except Exception as ex:
                        st.session_state["ab_error"] = "分析失败：%s" % ex

        if "ab_error" in st.session_state and st.session_state.get("ab_error"):
            st.error(st.session_state["ab_error"])
            st.session_state["ab_error"] = ""

        if "ab_result" in st.session_state and st.session_state["ab_result"]:
            r = st.session_state["ab_result"]
            if not r.get("ok"):
                st.error(r.get("error", "分析失败"))
            else:
                meta = st.session_state.get("ab_meta", {})
                m = r["metrics"]
                c = r["conclusion"]
                st.markdown(f"<div class='ab-verdict' style='border-color:{c['color']}'>"
                            f"<div class='ab-verdict-label' style='color:{c['color']}'>{meta.get('symbol', r['symbol'])} · VALUE CHECK</div>"
                            f"<div class='ab-verdict-value' style='color:{c['color']}'>{c['verdict']}</div>"
                            f"<div class='ab-verdict-why'>{c['why']}</div></div>", unsafe_allow_html=True)

                met = [
                    ("现价", "$%.2f" % m["close"], m["date"]),
                    ("PE（财年EPS）", ("%.1f" % m["pe"]) if m.get("pe") else "N/A", ("EPS %.2f" % m["eps"]) if m.get("eps") else "—"),
                    ("PE 近5年分位", ("%.0f%%" % m["pe_pct"]) if m.get("pe_pct") is not None else "N/A", "低=便宜"),
                    ("ROE 5年均", ("%.1f%%" % m["roe5"]) if m.get("roe5") is not None else "N/A", "≥20 卓越"),
                    ("毛利率 5年均", ("%.1f%%" % m["gm5"]) if m.get("gm5") is not None else "N/A", "≥40 定价权"),
                    ("净利率 5年均", ("%.1f%%" % m["nm5"]) if m.get("nm5") is not None else "N/A", "≥15 优秀"),
                ]
                mcols = st.columns(6)
                for col, (lab, val, sub) in zip(mcols, met):
                    with col:
                        st.markdown(f"<div class='ab-metric'><div class='ab-metric-label'>{lab}</div>"
                                    f"<div class='ab-metric-value'>{val}</div><div class='ab-metric-sub'>{sub}</div></div>",
                                    unsafe_allow_html=True)

                charts = r["charts"]
                if charts.get("price"):
                    st.image(charts["price"], width="stretch")
                if charts.get("financials"):
                    st.image(charts["financials"], width="stretch")
                gc1, gc2 = st.columns(2)
                with gc1:
                    if charts.get("gates"):
                        st.image(charts["gates"], width="stretch")
                with gc2:
                    if charts.get("masters"):
                        st.image(charts["masters"], width="stretch")
                if charts.get("scenarios"):
                    st.image(charts["scenarios"], width="stretch")

                st.markdown('<div class="ab-section-title">六关评分明细</div>', unsafe_allow_html=True)
                gate_rows = []
                for k, v in r["gates"].items():
                    sc_ = v.get("score", 0)
                    star = "★" * int(round(sc_)) + "☆" * (5 - int(round(sc_)))
                    reason = v.get("note") or "；".join(v.get("reasons", []))
                    gate_rows.append({"关卡": k, "评分": "%.1f / 5" % sc_, "星级": star, "依据 / 说明": reason})
                st.dataframe(pd.DataFrame(gate_rows), width="stretch", hide_index=True)

                st.markdown('<div class="ab-section-title">四大师视角对抗</div>', unsafe_allow_html=True)
                st.dataframe(pd.DataFrame([{"视角": k, "评分": "%.2f / 5" % v} for k, v in r["masters"].items()]),
                             width="stretch", hide_index=True)

                sc_ = m.get("scenarios") or {}
                if sc_:
                    st.markdown('<div class="ab-section-title">三情景估值（3年目标价）</div>', unsafe_allow_html=True)
                    sc_rows = []
                    for kk in ["bear", "base", "bull"]:
                        s = sc_[kk]
                        sc_rows.append({"情景": s["label"], "年化增长": "%.0f%%" % (s["growth"] * 100),
                                        "目标PE": s["pe"], "3年目标价": "$%.2f" % s["target"], "相对现价": "%+.0f%%" % s["upside"]})
                    st.dataframe(pd.DataFrame(sc_rows), width="stretch", hide_index=True)

                st.markdown('<div class="ab-section-title">镜子测试</div>', unsafe_allow_html=True)
                with st.container(border=True):
                    for line in r["mirror"]["lines"]:
                        st.markdown(line)
                    st.caption(r["mirror"]["note"])

                st.markdown('<div class="ab-section-title">风险提示与快速否决清单</div>', unsafe_allow_html=True)
                if r["flags"]:
                    for f in r["flags"]:
                        st.warning(f)
                else:
                    st.caption("本地引擎未检测到自动风险标记（人工风险仍需自行判断）")
                veto_rows = [{"#": i + 1, "否决项": v, "状态": "⚠ 需人工确认"} for i, v in enumerate(ab.VETO_LIST)]
                st.dataframe(pd.DataFrame(veto_rows), width="stretch", hide_index=True)

                st.markdown('<div class="ab-section-title">人工确认（补齐镜子测试）</div>', unsafe_allow_html=True)
                with st.container(border=True):
                    cc1, cc2, cc3 = st.columns(3)
                    with cc1:
                        ok_cap = st.checkbox("我理解这门生意，能一句话讲清它怎么赚钱", key="ab_ok_cap")
                    with cc2:
                        ok_mgmt = st.checkbox("我确认管理层值得信赖（诚信 / 资本配置）", key="ab_ok_mgmt")
                    with cc3:
                        ok_risk = st.checkbox("我能承受悲观情景下行", key="ab_ok_risk")
                    if ok_cap and ok_mgmt and ok_risk:
                        gate_names = ["能力圈", "好生意", "护城河", "管理层", "安全边际"]
                        avg = sum(r["gates"][k]["score"] for k in gate_names) / 5.0
                        ms_ = r["gates"]["安全边际"]["score"]
                        if ms_ <= 2:
                            verdict, vcolor, vwhy = "不通过", ab.APPLE_RED, "安全边际不足（%.1f/5），好公司买贵了也会亏钱" % ms_
                        elif avg >= 3.5:
                            verdict, vcolor, vwhy = "通过", ab.APPLE_GREEN, "六关平均 %.2f/5 且人工确认补齐 → 可进入深度研究阶段" % avg
                        else:
                            verdict, vcolor, vwhy = "灰色地带", ab.APPLE_ORANGE, "六关平均 %.2f/5，仍有关键争议点，需自行判断" % avg
                        st.markdown(f"<div class='ab-verdict' style='border-color:{vcolor}'>"
                                    f"<div class='ab-verdict-label' style='color:{vcolor}'>人工确认后结论</div>"
                                    f"<div class='ab-verdict-value' style='color:{vcolor}'>{verdict}</div>"
                                    f"<div class='ab-verdict-why'>{vwhy}</div></div>", unsafe_allow_html=True)
                    else:
                        st.caption("勾选全部三项后，系统将给出「人工确认后结论」（镜子测试补齐规则）")

                st.markdown('<div class="ab-section-title">导出报告</div>', unsafe_allow_html=True)
                md_path = os.path.join(r["out_dir"], "report.md")
                ab.export_md(r, md_path)
                with open(md_path, "r", encoding="utf-8") as fp:
                    md_text = fp.read()
                st.download_button("⬇ 下载研究报告（Markdown）", data=md_text,
                                   file_name="%s_ai_berkshire.md" % r["symbol"], mime="text/markdown",
                                   key="ab_dl")
                st.caption("报告与图表已导出至 %s" % r["out_dir"])
                st.caption("免责声明：本页由本地引擎生成，仅供个人研究参考，不构成投资建议；决策由用户人工执行。")

        st.divider()
        with st.expander("📚 方法论来源（导入的 Skill / 工具 / 行业报告）"):
            st.markdown("""
    - **Skill**（已安装至 `C:\\Users\\Young\\.codex\\skills`）：`investment-checklist`（巴菲特六关）、`quality-screen`（7 条去劣指标）、`investment-research`（四大师框架）、`financial-data`（数据交叉验证规范）
    - **工具**：复刻 ai-berkshire `tools/financial_rigor.py` 的三情景估值与精确计算逻辑
    - **行业报告参考**：AI 算力链 / 半导体芯片 / 存储 / AGI 太空 等主线赛道资料
    - **数据**：akshare 东财美股财务指标（2005 至今年报）+ 新浪美股日线（前复权）
    """)

    else:
        _render_skill_workbench(sel_skill)
        st.divider()
        with st.expander("📖 完整方法论（Skill 原文 · 完整保留不简化）"):
            st.markdown(sc.load_methodology(sel_skill))
        st.caption("免责声明：本页由本地引擎 + 导入 Skill 方法论生成，仅供个人研究参考，不构成投资建议；决策由用户人工执行。")
