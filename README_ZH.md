[English](README.md) | [简体中文](README_ZH.md)

# SPX 尾盘观察器 · 夜航社版

一个在本机运行的**只读** SPX / SPXW 0DTE 尾盘工作台。它在常规交易时段最后 30 分钟内综合指数价格结构、GEX 关键位、期权报价和已观察成交流，在本地网页上给出方向判断（偏多 / 偏空 / 中性 / 疑似 pin 盘 / 待命），并列出异常大单。

> 程序不下单，也不发送后台提醒。规则分只是观察结果，**不是概率**，作者设定的阈值也没有经过预测效果验证。风险自担，本项目不构成投资建议。

| 目录 | 内部版本 | 概要 |
|---|---|---|
| [`v1.0/`](v1.0/) | `0.2.18` | 原始版本：夜航社 REST / Flow 推送，可选 IBKR、Massive SPX，含演示模式 |
| [`v2.0/`](v2.0/) | `0.2.24` | 修复成交分类与投票，新增行情推送、额度优化和收盘归档 |

两个目录各自独立，均提供双语说明：`README_ZH.md` / `README_IBKR_ZH.md` 为作者原版中文，`README.md` / `README_IBKR.md` 为英文译本；验证记录同理：`VALIDATION_ZH.md` / `VALIDATION_IBKR_ZH.md` 为中文原版，`VALIDATION.md` / `VALIDATION_IBKR.md` 为英文译本。

---

## 架构

```
            ┌──────────── 数据源（--source 三选一）────────────┐
            │ nightwatch.py  夜航社 REST：期权链 / 报价 / GEX / Flow │
            │   └ flow_stream.py   Flow WebSocket 推送（可选）       │
            │   └ market_stream.py 行情 WebSocket 推送（v2，可选）   │
            │   └ Massive I:SPX 指数快照（可选，--massive-spot）     │
            │ ibkr.py        盈透 TWS / Gateway，只读               │
            │ demo.py        合成数据，无需 Key                     │
            └──────────────────────────┬───────────────────────────┘
                                       ▼
  engine.py ── 状态：现价、期权簿、成交、GEX 节点、评分、大单识别
     ├ mathmodel.py      BSM、隐含波动率、Charm
     ├ clock.py          交易日历（收盘前 30 分钟窗口），v2 增加 HTTPS 校时
     ├ subscriptions.py  在行情线预算内维护现价附近的行权价窗口
     ├ tail_journal.py   本次运行的方向记录
     ├ tail_space.py     （v2）V / A / 顺势 / M-W 结构与当前一段初判
     ├ market_context.py （v2）个股成交背景、多腿（蝶式）组合报价
     └ session_archive.py（v2）收盘 ZIP 归档，可同步到 Google Drive
                                       ▼
  app.py ── FastAPI + uvicorn，监听 127.0.0.1:8765
     GET /   GET /api/snapshot   GET /api/debug   GET /health
```

### 尾盘判断逻辑（根据代码整理）

1. **观察窗口**：用 `exchange_calendars`（XNYS）确认当日收盘时间，在收盘前 30 分钟内观察。v1.0 固定从美东 15:30 开始。
2. **价格结构**：使用新鲜的 SPX 上下文价，来源依次为 Massive 指数、夜航社现价，或由至少 3 组同执行价 Call/Put 推算的隐含远期价。程序据此识别三种结构：
   - 顺势：连续三段高低点同向移动，或在 GEX 节点外侧停留至少 30 秒。
   - V / A 反转：两个方向各走至少 3 点，并回收至少一半。
   - pin 盘：价格在正 GEX 节点附近 3.5 点以内反复穿越。
3. **成交流**：夜航社 SPXW 0DTE 聚合订单按 `aggregate_id` 去重，只计新增张数。每笔成交的主动方向按**该笔自带的 NBBO** 判断。放量的条件是最近完整一分钟达到此前 3 分钟中位数的 1.5 倍以上，且不少于 50 张。
4. **评分**：价格结构（25 分，扣除已计入的节点 / 回收分）、GEX 节点突破、成交和放量合成 CALL / PUT 分数。分差达到 **21 分**才给出方向，否则判为中性。单独一笔聚合订单不能决定方向。
5. **异常大单**：当日 SPXW、触发时平值或虚值、Ask 在 $0.05–$4.00 之间，且估算主动买入不少于 50 张或 $50,000。距参考价 10 点以内的标为「尾盘候选」。
6. **额度与安全**：每个主机同一时间只发一个请求，设有月度 units 上限（`NIGHTWATCH_MAX_UNITS`）和请求限速。长期 Key 只用于本机发出的 REST 请求，不会进入网页；WebSocket 握手使用短期凭据。

---

## 作者原版备注与版本演进

### v1.0 备注
默认接入**夜航社（Nightwatch）API** 即可运行，只需准备夜航社 API Key。开发者也可以自行扩展，接入个人券商 API 以获得更好的体验。代码已内置盈透（TWS / IB Gateway，只读）适配器（`--source ibkr`，见 `v1.0/README_IBKR.md`）。

### v2.0 核心更新
1. **扫单方向识别修复与多腿过滤**：按该笔自带的 NBBO 判断方向，成交价不低于 Ask 判为买入，不高于 Bid 判为卖出；锁价时回退到上游给出的方向。组合单、多腿（`leg_count > 1`）和含股票腿的订单不参与方向投票。
2. **尾盘主方向流投票升级（买卖权重平衡版）**：偏多由 Call 买入**或 Put 卖出**支持，偏空由 Put 买入**或 Call 卖出**支持。v1.0 只统计同类权利的订单。仍要求至少两笔不同的聚合订单。
3. **修复偶发报价源时间领先本机时钟时的诊断代码解包错误**：报价源时间超前本机时钟时，改为返回结构化的 `clock_ahead` 状态。同时新增基于 HTTPS `Date` 响应头的自动校时。
4. **补齐休市 / 周末收到缓存指数点位时的空值保护**：不在已确认开市时段内、价格缺失或不大于 0 的指数数据会被忽略。
5. **当日 0DTE 期权链完整加载后，刷新间隔由 60 秒改为 15 分钟**（`CHAIN_REFRESH_LOADED = 900`），大幅减少无效的 API 额度消耗。

其他 v2.0 变化（详见目录内 0.2.19–0.2.24 说明）：可选行情 WebSocket 推送；收盘复盘归档（ZIP，可用 `configure_drive_sync.cmd` 同步到 Google Drive）；M / W 形态处理；「当前这一段」显示；报价恢复改进。

---

## 安装、配置与启动

环境要求：**Windows + Python 3.12**（`.cmd` 启动脚本调用 `py -3.12`）。Python 代码本身也能在 macOS / Linux 上运行。

```bash
cd v2.0            # 或 v1.0
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# fastapi, uvicorn, httpx[socks], exchange-calendars, tzdata, ibapi

pip install -r requirements-stream.txt   # 可选：websockets（Flow / 行情推送）
pip install -r requirements-dev.txt      # 可选：测试依赖
```

### 配置密钥
程序只读取**环境变量**，不会自动加载 `.env` 文件。可用变量见 [`.env.example`](.env.example)。

```bat
set NIGHTWATCH_API_KEY=YOUR_NIGHTWATCH_API_KEY
```
没有设置时，夜航社启动脚本会在终端提示输入。输入内容隐藏，也不会被保存。

### 启动

| 模式 | Windows 双击 | 命令 |
|---|---|---|
| 演示（无需 Key） | `start_demo.cmd` | `python -m observer.app --source demo` |
| 夜航社 REST | `start_nightwatch.cmd` | `python -m observer.app --source nightwatch` |
| 夜航社 + 推送 | `start_nightwatch_stream.cmd` | 先设置 `NIGHTWATCH_FLOW_STREAM=1`（v2 另设 `NIGHTWATCH_MARKET_STREAM=1`），再运行上一行命令 |
| + Massive SPX 指数 | `start_nightwatch.cmd --massive-spot` | `... --source nightwatch --massive-spot` |
| 盈透（只读） | — | `python -m observer.app --source ibkr --ib-port 4002` |

启动后浏览器打开 **http://127.0.0.1:8765**。端口被占用时加 `--port 8767`。`preview_workstation.html` 可离线查看合成场景。运行测试：`python -m pytest tests`。

REST 和推送两个入口不要同时开。同一夜航社账号只允许一条活跃的 Flow 推送连接。

---

## 出处声明

- **原作者**：**Alpha夜航社** 群成员 `KKAFA（闪光的狱友）`，原创并开源发布本项目。
- **整理归档**：`yy`（[@gongxy810](https://github.com/gongxy810)），整理 v1.0 / v2.0 两个版本并补充中英双语文档。

夜航社、Massive 和盈透均为第三方服务，使用时须遵守各自的 API 条款与额度规定。
