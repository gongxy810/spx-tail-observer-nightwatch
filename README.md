[English](README.md) | [简体中文](README_ZH.md)

# SPX Tail Observer · Nightwatch Edition

A local, **read-only** closing-bell workstation for SPX / SPXW 0DTE options. It watches the last 30 minutes of the regular session, combines index price structure, GEX levels, option quotes and observed order flow, and shows a directional read (bullish / bearish / neutral / suspected pin / standby) plus unusual large orders, all in a local web page.

> It never places orders and sends no background alerts. Scores are rule-based observations, **not probabilities**, and the author's thresholds have not been validated as predictive. Use at your own risk; nothing here is investment advice.

| Folder | Internal version | Summary |
|---|---|---|
| [`v1.0/`](v1.0/) | `0.2.18` | Original release: Nightwatch REST/Flow stream, optional IBKR & Massive SPX, demo mode |
| [`v2.0/`](v2.0/) | `0.2.24` | Fixes to flow classification and voting, market-data stream, quota savings, session archive |

Each folder is self-contained and has bilingual notes: `README.md` / `README_IBKR.md` (English translations) and `README_ZH.md` / `README_IBKR_ZH.md` (author's original Chinese). The same applies to `VALIDATION.md` / `VALIDATION_IBKR.md` (English) and `VALIDATION_ZH.md` / `VALIDATION_IBKR_ZH.md` (Chinese).

---

## Architecture

```
            ┌──────────── data sources (choose one with --source) ────────────┐
            │ nightwatch.py  Nightwatch (夜航社) REST: chain / quotes / GEX / flow │
            │   └ flow_stream.py   Flow WebSocket push (optional)                 │
            │   └ market_stream.py Market-data WebSocket push (v2.0, optional)    │
            │   └ Massive I:SPX index snapshot (optional, --massive-spot)         │
            │ ibkr.py        Interactive Brokers TWS / Gateway, read-only         │
            │ demo.py        Synthetic feed, no key needed                        │
            └───────────────────────────────┬────────────────────────────────────┘
                                            ▼
  engine.py ── state: spot, option book, trades, GEX nodes, scoring, large-order detection
     ├ mathmodel.py     Black-Scholes, implied vol, charm
     ├ clock.py         exchange_calendars session (close-30 min window), HTTPS time sync (v2)
     ├ subscriptions.py strike window around spot within the market-line budget
     ├ tail_journal.py  per-run direction journal
     ├ tail_space.py    (v2) V / A / trend / M-W leg structure, preliminary leg read
     ├ market_context.py(v2) stock tape context, multi-leg (butterfly) pricing
     └ session_archive.py (v2) per-session ZIP archive, optional Google Drive copy
                                            ▼
  app.py ── FastAPI + uvicorn on 127.0.0.1:8765
     GET /  (static/index.html)   GET /api/snapshot   GET /api/debug   GET /health
```

### How the closing-bell read works (from the code)

1. **Window**: the trading calendar (`exchange_calendars`, XNYS) confirms today's close; observation runs during the final 30 minutes (v1.0 used a fixed 15:30 ET start).
2. **Price structure**: fresh SPX context prices (Massive index, Nightwatch spot, or put-call-parity implied forward from at least 3 strike pairs) are checked for a trend (three successive higher/lower swings, or holding outside a GEX node for 30 s or longer), a V / A reversal (moves of at least 3 points each way with 50% or more retraced), or a pin (range of 3.5 points or less around a positive-GEX node with repeated crossings).
3. **Flow**: Nightwatch aggregated SPXW 0DTE orders are deduplicated by `aggregate_id` (only new size counts). Each print's aggressor side is classified against **its own NBBO** at execution time. Volume confirmation requires the last completed minute to be at least 1.5× the median of the 3 prior minutes, with at least 50 contracts.
4. **Score**: price structure (25 pts, minus node/reclaim points already counted), GEX node breaks, flow and volume combine into a CALL/PUT score. A **21-point margin** is needed for a direction; otherwise the read is neutral. A single aggregate order can never decide direction alone.
5. **Large orders**: SPXW 0DTE, ATM/OTM at trigger, ask $0.05–$4.00, and at least 50 contracts or $50,000 estimated aggressive buy. Orders within 10 points of the reference price are flagged as "tail candidates".
6. **Quota safety**: the code enforces a single in-flight request per host, a monthly unit cap (`NIGHTWATCH_MAX_UNITS`), and rate limits. The API key is used only for local REST calls and never reaches the browser. WebSocket handshakes use short-lived stream tokens.

---

## Author's notes & version history

### v1.0
Works out of the box with the **Nightwatch (夜航社) API**. You only need a Nightwatch API key. Developers can also extend it with **their own broker API** for a better experience. An Interactive Brokers (TWS / IB Gateway, read-only) adapter is already included (`--source ibkr`, see `v1.0/README_IBKR.md`).

### v2.0: core updates
1. **Sweep direction detection fix & multi-leg filtering.** Aggressive prints at or above the ask are classified BUY and at or below the bid SELL, using the aggregate's own NBBO. Locked markets fall back to the upstream side. Packages, multi-leg (`leg_count > 1`) and stock-tied orders are excluded from directional votes.
2. **Closing-bell dominant flow voting upgrade with balanced buy/sell weighting.** A bullish bias is now supported by Call BUY **or Put SELL**, and a bearish bias by Put BUY **or Call SELL**. v1.0 counted only same-right orders. At least two distinct aggregates are still required.
3. **Fixed diagnostic code unpacking error** when the quote source timestamp occasionally leads the local system clock. Clock-ahead quotes are now reported as a structured `clock_ahead` status. HTTPS `Date`-based time sync was also added.
4. **Added null-value protection** when receiving cached index levels during market close or weekends. Index rows outside a verified open session, or with a non-positive or missing price, are ignored.
5. **Reduced the 0DTE option chain refresh interval from 60 s to 15 min** (`CHAIN_REFRESH_LOADED = 900`) after today's chain has fully loaded. This cuts redundant API quota usage significantly.

Additional v2.0 changes from the bundled notes (0.2.19 to 0.2.24): optional market-data WebSocket, a per-session review archive (ZIP, optional Google Drive copy via `configure_drive_sync.cmd`), M/W pattern handling, a "current leg" display and quote-recovery improvements.

---

## Installation & running

Requirements: **Windows + Python 3.12** (the `.cmd` launchers use `py -3.12`). The Python code itself also runs on macOS and Linux.

```bash
cd v2.0            # or v1.0
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# fastapi, uvicorn, httpx[socks], exchange-calendars, tzdata, ibapi

pip install -r requirements-stream.txt   # optional: websockets (Flow / market push)
pip install -r requirements-dev.txt      # optional: tests
```

### Configure keys
The program reads **environment variables** only. It does not load a `.env` file automatically. See [`.env.example`](.env.example).

```bat
set NIGHTWATCH_API_KEY=YOUR_NIGHTWATCH_API_KEY
```
If the key is unset, the Nightwatch launcher asks for it in the terminal with hidden input and does not save it.

### Start

| Mode | Windows double-click | Command |
|---|---|---|
| Demo (no key) | `start_demo.cmd` | `python -m observer.app --source demo` |
| Nightwatch REST | `start_nightwatch.cmd` | `python -m observer.app --source nightwatch` |
| Nightwatch + push | `start_nightwatch_stream.cmd` | set `NIGHTWATCH_FLOW_STREAM=1` (v2: also `NIGHTWATCH_MARKET_STREAM=1`) then as above |
| + Massive SPX index | `start_nightwatch.cmd --massive-spot` | `... --source nightwatch --massive-spot` |
| IBKR (read-only) | — | `python -m observer.app --source ibkr --ib-port 4002` |

Then open **http://127.0.0.1:8765**. Use `--port 8767` if the port is busy. `preview_workstation.html` shows synthetic scenarios offline. Run the tests with `python -m pytest tests`.

Don't run the REST and stream launchers at the same time. Nightwatch allows only one active Flow stream per account.

---

## Credits

- **Original author**: `KKAFA（闪光的狱友）`, a member of the **Alpha夜航社** community, who created and open-sourced this project.
- **Archived & documented by**: `yy` ([@gongxy810](https://github.com/gongxy810)), who organized v1.0 and v2.0 and wrote the bilingual docs.

Nightwatch (夜航社), Massive and Interactive Brokers are third-party services. Their API terms and quotas apply.
