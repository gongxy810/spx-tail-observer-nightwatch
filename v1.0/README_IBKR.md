[English](README_IBKR.md) | [简体中文](README_IBKR_ZH.md)

# SPX Closing-Bell Observer · IBKR Read-Only Edition v0.1

> English translation of the author's original Chinese notes ([README_IBKR_ZH.md](README_IBKR_ZH.md)).

A single-process dashboard on one local computer: Feed of unusual activity, Strike Leader, in-window GEX and Playbook.
Market data lives only in memory at run time. There is no database, no stored tick data, no connection to Nightwatch or Databento, and no LLM calls.

**This is a runnable first version; a real IBKR connection has not been verified in this delivery.** By default it starts a clearly labelled fake-data demo.
Demo prices, trades, OI and model states are all synthetic and must not be used for trading decisions.

## 1. See the interface first

Requires Python 3.12 (the code is also compatible with 3.11). In this extracted folder, run:

```bash
python -m venv .venv
```

Activate the virtual environment on Windows:

```powershell
.venv\Scripts\Activate.ps1
```

Activate the virtual environment on macOS / Linux:

```bash
source .venv/bin/activate
```

Install and run:

```bash
python -m pip install -r requirements.txt
python -m observer.app --source demo
```

Open **http://127.0.0.1:8765** in your browser.
The fake-data clock always starts at 15:50 ET on 2026-11-13 and runs forward, synthesizing an 80-second baseline first; it is independent of your computer's date.
After the demo day's close, the Playbook goes to standby as normal; restart to run the demo again.

## 2. Connect to IBKR

Run and sign in to IB Gateway or TWS on this machine. The program neither needs nor collects your account password or API keys.

In the Gateway / TWS API settings:

1. Enable the Socket API client (the exact label depends on your TWS/Gateway version).
2. **Check Read-Only API.** This program requests only contracts and market data and never calls account write endpoints.
3. Keep local-only connections allowed, and confirm the socket port.
4. Confirm the account has **API entitlements for real-time SPX index data and real-time SPXW option data**.
   Seeing real-time data on the web or mobile app does not prove the API entitlement exists.

Common default ports (your software settings are authoritative):

| Login | Paper port | Live port |
| --- | --- | --- |
| IB Gateway | 4002 | 4001 |
| TWS | 7497 | 7496 |

For example, IB Gateway paper login:

```bash
python -m observer.app --source ibkr --ib-port 4002
```

For example, TWS paper login:

```bash
python -m observer.app --source ibkr --ib-port 7497
```

The port only decides which local Gateway to connect to; it never gives this program trading behaviour. Whether you use a paper account,
and whether paper data has real-time entitlement, must be confirmed in your own IBKR environment.

Outside regular trading hours the real adapter stays on standby and never passes delayed or previous-day quotes off as real-time readings.
After RTH begins it discovers same-day SPXW contracts and subscribes after validating each specific contract; only data confirmed as real-time enters calculations.
**This version does not monitor GTH or after-hours.** Half days use the XNYS calendar's early close, so the fixed 15:30 Playbook window does not start.

By default 20% of market-data lines are reserved, usually giving 78 options + 1 SPX line; VIX is off by default.
If your own TWS also has many market-data lines open, lower `IB_MARKET_LINES`, for example to 60.
When the window shifts, old contracts are kept for at most 60 seconds; it prefers to wait for freed capacity rather than over-subscribe.
On an insufficient-lines error it shrinks the budget; after three consecutive errors it stops retrying and waits for you to adjust the configuration and restart.

### Environment variables

| Variable | Default | Description |
| --- | --- | --- |
| `OBSERVER_SOURCE` | `demo` | `demo` or `ibkr` |
| `OBSERVER_PORT` | `8765` | Local web port; listens only on 127.0.0.1 |
| `IB_HOST` | `127.0.0.1` | Gateway address |
| `IB_PORT` | `4002` | Gateway/TWS port |
| `IB_CLIENT_ID` | `71` | API client ID; avoid clashing with your other programs |
| `IB_MARKET_LINES` | `100` | Total market-data lines you allot for this program; 20% of these are reserved |
| `ENABLE_VIX` | `0` | `1` also subscribes VIX, using one line |
| `MODEL_RATE` | `0.04` | BSM annual rate assumption; not the current market rate |
| `MODEL_DIVIDEND` | `0.012` | BSM annual dividend yield assumption |

CLI arguments can override the port, data source and client ID; see `python -m observer.app --help`.

The official IBKR Python SDK is imported as `ibapi`. This project's requirements provide a pip-installable entry from PyPI;
if your latest Gateway requires a specific SDK version, install the Python SDK from IBKR's official API installer.
Follow the official instructions rather than configuring IBKR based on experience with other brokers.

## 3. Broker capability checklist

Checked on 2026-11-15. **"Supported by official docs" and "verified on a real account connection" are listed separately.**

| Item | Official docs and approach in this version | Verification scope this time |
| --- | --- | --- |
| SPX / SPXW real-time coverage and entitlements | [Market data subscriptions](https://www.interactivebrokers.com/docs/general/market-data-subscriptions/popular-market-data-subscriptions/introduction): SPX index and option entitlements checked separately; real-time requested, never silently using delayed data | Not signed in to a user account; entitlements unconfirmed |
| Concurrent subscriptions and request rate | [Market data limitations](https://www.interactivebrokers.com/docs/tws-api/doc/md/market-data-limitations): limits depend on the account; this version defaults to 100 lines with 20% reserved, and outbound requests are limited to 20/s | Fake source simulated a one-way 100-point window move within budget; real account limits unconfirmed |
| Real-time option ticks, aggressor side | [Tick-by-tick](https://www.interactivebrokers.com/docs/tws-api/doc/md/live-ticks): options have no real-time tick-by-tick API; not called, and no real aggressor side is claimed | Replaced by cumulative volume deltas; three quality tiers have offline checks |
| Quote form and frequency | [Streaming Data](https://www.interactivebrokers.com/docs/tws-api/doc/md/streaming-data): aggregated sampling; unchanged quotes may not be re-sent, so a single unchanged Bid/Ask is not treated as a dead line | Repeated same-price trades and asynchronous quote updates have offline checks |
| Greeks / IV | [Options & Greeks](https://www.interactivebrokers.com/docs/tws-api/doc/md/option-greeks): model computation from `reqMktData`, tick 13; usually requires underlying and option entitlements | Local IV inversion when stale/missing, checked against math references; real responses unverified |
| OI | [Streaming Data](https://www.interactivebrokers.com/docs/tws-api/doc/md/streaming-data): generic tick 101, Call tick 27 / Put tick 28 | Whether specific SPXW contracts return it is unverified on an account; nulls are kept, never filled with 0 |
| OI date | The TWS tick has no verifiable business date; this version labels it "assumed previous trading day" | The assumed date comes from the trading calendar; no claim that the API confirms the actual date |
| Real-time SPX index level | SPX IND/CBOE confirmed via contract lookup, L1 subscribed; [entitlement notes](https://www.interactivebrokers.com/docs/general/market-data-subscriptions/popular-market-data-subscriptions/introduction) | Not verified live; this version stands by without a spot price and has no SPY/parity substitute |
| Read-only mode | [IBKR API Release Notes](https://www.interactivebrokers.eu/cn/software/api_releasenotes_beta.php): TWS/Gateway can enable Read-Only API; this program never calls trading/account write methods | Offline request whitelist check done; the GUI checkbox must be confirmed by the user, as the API cannot toggle it for you |
| Contract discovery | [Option Chain](https://www.interactivebrokers.com/docs/tws-api/doc/contracts/option-chains): `reqSecDefOptParams` + `reqContractDetails`, confirming SPXW, date, 100 multiplier and the specific contract | Request shape and response mapping verified offline; real contract resolution unverified |
| Reconnect and gateway | [Official TWS API](https://www.interactivebrokers.com/docs/tws-api/): local socket; this version reconnects with backoff after disconnect and rebuilds all cumulative baselines | The path that uses the first post-reconnect value as baseline is checked; real reconnects and scheduled re-logins unverified |

## 4. How to read each value

### Feed / Strike Leader

- Trigger types for the same contract within 10 seconds are merged into one row; amount and update count are added only once.
- `VOL ×` and `PREM ×` compare against the average equal-length window over the past 1/3/5-minute base; at least a 60-second baseline is required first.
  The base period excludes the current window; with an insufficient base, no exaggerated infinite multiple is computed.
- A large estimated aggressive buy triggers when a single **cumulative-volume delta** is at least 50 contracts or the estimated premium is at least $50,000.
  "One update of 50 contracts" does not mean exactly one 50-contract trade happened in the market.
- The `ASK BUY` denominator includes observed volume of unknown direction; the status bar separately reports the coverage of classifiable direction.
- Quality 1.0 / 0.8 / 0.5 etc. are input-quality tiers defined by convention and **have not been probability-calibrated**.
- After every resubscription, reconnect or cumulative-volume drop, the first cumulative value only sets the baseline. Full-day cumulative volume is never reported as a sudden large order.
- "当日已观察" (Observed today) includes only activity observed while this program was running and subscribed; it is not the exchange's complete daily data.
- If a contract's Last stays unchanged for a long time, the value from this subscription may still be used for a lower-tier estimate; Last is never carried across subscriptions.
- Alerts are only for ATM/OTM contracts with an ask of $0.05–$4.00. An empty feed when conditions are not met is normal.

### GEX / Skew / Charm

- GEX covers only the current ATM subscription window: `gamma × OI × 100 × spot² × 0.01`, positive for Calls and negative for Puts.
  This is a fixed-sign scenario, not real market-maker net positioning, and not a replica of Nightwatch's Dealer GEX.
- The coverage denominator is the number of contracts that should be monitored; contracts without valid Gamma/OI are never implicitly counted as 0.
  Below 20% coverage, total GEX and positive/negative status are not output.
- OI usually reflects the previous trading day; same-day new 0DTE positions are not fully captured by this input.
- IV prefers newer inputs: a newer valid quote may be inverted locally first; broker model values older than 5 seconds count as stale.
  Local inversion rejects crossed quotes, wide spreads, quotes outside no-arbitrage bounds or with too little Vega.
- RR25 uses OTM contracts on both sides near 25Δ; it abstains when too far off or with insufficient coverage.
- Charm is the local derivative of "Delta change from elapsed time", converted to dollars per minute; it is not guaranteed linear near expiry.
- **The original brief's position assumptions for GEX and Charm are inconsistent.** This version keeps them as two clearly labelled scenarios:
  GEX uses Calls positive / Puts negative; Charm by default assumes market makers are net short on both sides. It never claims they come from the same real position book.
- Skew and Charm have no panel of their own; they appear only in Playbook evidence tags and `/api/debug`.

### Playbook

- A rule-based lean is output only from 15:30 ET to the day's close. Market closed, disconnected, delayed data, stale spot, insufficient quote coverage,
  and the rebuild period after a queue drop all give `STAND_BY`.
- The margin threshold is 21; Charm's 20 points alone never produce CALL/PUT.
- The C/P bias uses observed volume by default; it does not claim Call trades are buy-to-open, and it does not identify institutions.
- "Nearby node" is explicitly defined in this version as within 10 SPX points of spot; breaks/rejections use price samples from the last 180 seconds.
  These are explicit defaults for implementation ambiguities and have not been shown to have predictive advantage.
- The rejection pattern also adds Charm and ATM volume points, partly reusing existing evidence; the score cannot be treated as a probability combining independent evidence.
- The reference contract lists only the valid quoted contract in the same direction with the largest in-band volume; it is not a buy recommendation.

All thresholds come from the original brief's initial values or the explicit defaults above and **are not guaranteed to work in other periods or on other brokers' data**.
Having no trading write permission does not mean the information's accuracy is guaranteed.

## 5. What this version does and does not do

Done: single IBKR adapter, fake data, dynamic subscriptions, four panels, short-term memory, data quality and standby states, trading calendar,
BSM/IV, OI-missing degradation, reconnect baselines, quota backoff, read-only debug endpoint.

Not done: database, storing market data, a historical replay product, backtesting, shadow copy-trading, automated trading, other broker adapters,
Premium/NET/HIRO curves, separate Skew/Charm panels, the optional 15:10 butterfly hint.

The "score 100" from the screenshots was not copied: the interface shows data quality and the Playbook rule score, and neither is called a win rate.
The extra text rules from the screenshots ("IV spike resonance", "counter-trend large buy at a node") were not implemented; the top summary in this version comes from Feed items that actually triggered.
When underlying data is missing, SPY or another underlying is never quietly substituted.

Real TWS/Gateway, live SPXW entitlements, real reconnects, continuous running and peak throughput are all unverified.
When `ibapi` or the calendar dependency is missing, it shows the reason and stands by rather than faking a live connection.

## 6. Checks

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

The checks use fake data, hand-calculated references and SDK request stubs, and need no account or paid market data.
Main coverage: option pricing references, IV inversion, Charm time sign, first cumulative value, same-price updates, isolation of old prices across subscriptions,
delay/disconnect, volume reset, queue drops, window shifts, early close, missing OI, Charm alone cannot pick a side, read-only API routing.

The tests do not prove the signals are profitable and do not replace checking a real connection on your machine.

## 7. Files

```text
observer/app.py              Local web page, read-only API and calculation loop
observer/ibkr.py             IBKR contract and market-data adapter
observer/engine.py           In-memory state, unusual activity, models and Playbook
observer/mathmodel.py        BSM, IV inversion, Charm time derivative
observer/subscriptions.py    Subscription budget and 60-second unsubscribe grace
observer/clock.py            Trading calendar, time zones and half days
observer/demo.py             Clearly labelled synthetic market data
observer/static/index.html   Single-page UI with no build step
tests/test_observer.py       Offline checks
```

These are programming project deliverables, not automated trading instructions. Always start a real source only with data entitlements and gateway settings you have confirmed yourself.
