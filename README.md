# 鑫煜投资量化对冲交易系统 (XinYu Quant Hedged Trading System)

> 纯 Python + Streamlit 本地应用：实时接入美股行情，输出 K 线、市场温度、五维评分、战法信号与「决策卡」。做多 + 做空双视角，**人工决策辅助，不自动交易。**

## 功能

- 📊 **决策总览**：市场温度计（纳斯达克科技主线）、K 线 + MA5/10/20/60 + **KDJ 金叉/死叉做多做空标记**、成交量、KDJ(K/D/J) 指标栏、**MACD(DIF/DEA/柱)**、周期切换（分时/日线/周线/月线）、实时报价、决策卡
- 🧭 **五维评分**：赛道 / 成长 / 估值 / 风险 / 趋势 雷达图 + 质量×时机矩阵 + 市场温度历史
- 📡 **战法信号**：KDJ 金叉/死叉、MACD+KDJ 双指标共振、五日线纪律、量能确认、均线状态、分歧周期、60日区间；3221 分批卖出进度
- ⚡ **超短线战法**：看大盘做超短（只做最强票）——大盘环境评分、分时 V/W/M 形态识别、五个最选股、单笔≤5% 仓位、3%/5%/7%/10% 止盈阶梯与 -1.5%/-3% 止损、T+0/T+1/T+3/T+5 出场周期、超短线决策卡
- 📚 **大师智慧**：格雷厄姆/林奇/达利欧/马克斯/芒格/巴菲特六本经典提炼，实时核对（市场先生情绪、宏观周期、公司类型、安全边际、芒格逆向清单、第二层思维），并写入决策卡
- ⚖️ **做空体系**：与做多体系对立统一（共性/镜像/矛盾/个性），反向 KDJ 逼空、反向五日线、放量滞涨、宏观事件驱动，做空评分+评级+8项风控+做空决策卡
- 🦅 **AI 巴菲特 · Skill 工作台**：集成 [xbtlin/ai-berkshire](https://github.com/xbtlin/ai-berkshire) 的 21 个 Skill（价值投资体检/财报精读/行业研究/管理层纵深/组合管理/新闻脉搏…），每个 Skill 可展开查看方法论原文、运行本地数据分析并自动生成完整研究文章
- 🔄 **实时数据**：akshare(新浪) 日线 + yfinance 兜底 + Finnhub 可选实时

## 快速开始

```powershell
git clone https://github.com/younglc16/xinyu-hedge-quant-system.git
cd xinyu-hedge-quant-system
python -m pip install -r requirements.txt
streamlit run app.py
```

浏览器打开 http://localhost:8501

## 可选：接入 Finnhub 实时行情

1. 到 https://finnhub.io 注册免费 Key
2. 在项目目录创建 `.env` 文件（参照 `.env.example`），或设置环境变量：

```powershell
$env:FINNHUB_API_KEY="你的Key"
streamlit run app.py
```

## 可选：Skill 工作台方法论原文

系统内置 21 个 ai-berkshire Skill 的分析引擎；如需在「方法论」面板显示完整原文，请将 [xbtlin/ai-berkshire](https://github.com/xbtlin/ai-berkshire) 仓库中的 `codex-skills` 目录克隆到本地，并设置环境变量：

```powershell
$env:SKILLS_ROOT="你的 codex-skills 目录路径"
streamlit run app.py
```

未设置时方法论区域显示占位提示，不影响其余功能。

## 目录结构

```
xinyu_hedge_quant_system/
├── app.py              # Streamlit 主界面
├── data_provider.py    # 数据层（akshare/yfinance/Finnhub）
├── indicators.py       # KDJ/RSI/MA/MACD/量比 + 战法信号
├── scoring.py          # 市场温度 / 五维评分 / 质量×时机矩阵
├── decision_card.py    # 决策卡 Markdown 生成
├── master_insights.py  # 大师智慧：六本经典精华 + 可计算检查
├── short_system.py     # 做空体系：对立统一矩阵 + 信号/评分/风控/决策卡
├── shortterm.py        # 超短线战法：大盘环境/分时形态VWM/五个最/仓位/止盈止损
├── ai_berkshire.py     # AI 巴菲特：六关清单/四大师/三情景/图表导出
├── skills_center.py    # Skill 工作台：21 个 ai-berkshire Skill 引擎 + 报告生成
├── assets/             # 界面图片素材
├── requirements.txt
├── .streamlit/config.toml  # 白金色主题
├── xinyu_watchdog.py   # 本地看门狗：服务掉线自动重启
└── start.bat           # Windows 一键启动
```

## 修改观察列表 / 赛道映射

编辑 `data_provider.py` 中的 `WATCHLIST` 与 `SECTOR_MAP`（当前含 AI 算力链：NVDA/MU/SPIR/AMD/TSM/SMCI/AVGO/VRT…）。

## 说明

- 市场温度 = 指数 RSI(50%) + 相对 MA20(30%) + 60日区间位置(20%)，0-100°C
- 红涨绿跌（A 股习惯）；如需美股习惯可在 `app.py` 中交换 Candlestick 颜色
- 市场范围：当前系统只做美股（纳斯达克科技主线）+ 美股上市中概股（PDD/BABA/JD 等全部放行）；仅排除港股与 A 股市场
- KDJ 战法：金叉（K 上穿 D）做多、死叉（K 下穿 D）做空，低位金叉/高位死叉信号更强；MACD+KDJ 双指标共振进一步过滤
- 仅供个人研究参考，不构成投资建议

## License

[MIT](./LICENSE)