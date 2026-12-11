[English](README.md) | [简体中文](README_ZH.md)

# SPX Closing-Bell Workstation · "Tail Lottery" v0.2.18

> English translation of the author's original Chinese notes ([README_ZH.md](README_ZH.md)). UI labels are shown in their original Chinese, with English in parentheses.

**Closing-bell direction and unusual large orders share one panel.** The top shows bullish, bearish, neutral, suspected pin or standby, plus trend, V-shape and A-shape hints. Below, each observed unusual order takes one row and can be expanded to see its follow-up quotes. You start it manually. The direction window runs from 15:30 ET to the day's close. Alerts appear only in the visible web page. It places no orders and sends no background notifications.

## How to upgrade

Press **Ctrl+C** in the old CMD window. Copy the contents of `spx_tail_observer` from the new package into the folder that holds your existing `start_nightwatch.cmd`, merging and overwriting files with the same name, and keep `.venv`. After starting, open **http://127.0.0.1:8765** and press **Ctrl+F5**. The top-left corner and `/health` should show `0.2.18`.

- **Try trade push:** double-click `start_nightwatch_stream.cmd`. The first run may install the WebSocket dependency. Use your usual Nightwatch key. "夜航社 · Flow 推送" (Nightwatch · Flow push) in the top-right corner means the subscription is active. Click "数据详情" (Data details) to see hand-over or fallback reasons.
- **Keep the original method:** double-click `start_nightwatch.cmd` to use REST polling as before. Don't run both launchers at the same time.

Open **preview_workstation.html** in the package to view twelve synthetic scenarios offline, including the states before and after the push hand-over. No key or quota is needed. Restarting the real program still clears this run's observation records and any windows that need to build up.

## Optional: real-time Flow push

Subscribes to single-leg aggregated orders for same-day SPXW expiries. Push and REST are merged by the same aggregate ID; when fills are merged, only the added amount counts. In push mode the order's `occurred_at` is shown as the actual time; the end of the five-minute bucket is not treated as the trade time.

Push only delivers updates created after you subscribe. The program first uses REST to check the period before the subscription and any disconnect gaps, then stops regular Flow polling once connected. If pagination never catches up, push can still take over after it has continuously covered the entire 10-minute observation window. REST resumes on disconnect. When the vendor requests a resync, observation windows that overlap the old view stay marked as unconfirmed. While trade coverage is unconfirmed, the composite direction keeps waiting under the original rules. Trend, V/A, suspected pin and the original unusual-order filters are unchanged.

Exchanging short-lived credentials and receiving push do not consume monthly units. REST backfill pages, GEX and contract quotes are still metered as before. The WebSocket handshake uses a short-lived credential. The long-lived key is used only for the local program's requests to the official REST API and never reaches the web page. You need `stream:read` or `data-api:read` and the matching plan. One account allows only one active Flow push connection; without permission, or if a connection already exists, the program falls back to REST automatically. See the official [streaming overview](https://docs.yehangshe.com/api/streaming/overview) and [Flow page](https://docs.yehangshe.com/api/streaming/flow).

## Reading the screen quickly

- **Start with the closing-bell direction on the right.** Quotes, GEX and trade confirmation each have a status badge. Click "查看确认条件及覆盖进度" (View confirmation conditions and coverage progress) for the exact reasons. On narrow screens this column is shown first.
- **The middle shows key levels and near-price money flow.** When GEX is valid and the context price is fresh, it shows the nearest key level, Call Wall and Put Wall, and their distance in points. Below, for the last 5 minutes and within ±10 points of spot, it lists the observed volume of same-day SPXW Calls and Puts, estimated buy premium minus estimated sell premium, and unknown premium. Unknown is excluded from the net. When trades have gaps the row is marked "部分样本" (partial sample); after the close or when inputs are stale, no live net is shown. It uses only existing market data and observed trades, makes no extra API requests, and takes no part in direction scoring.
- **Click a large order.** When data at the same strike exists, the ladder, GEX node and matching Call/Put quote are located and highlighted. Switch to "方向记录" (Direction log) to review price-action states during this run.

## Large-order context and intraday log

- **Expand an unusual large order** to see "首次触发时背景" (Context at first trigger). It is based on the most recent saved evaluation within 15 seconds before the first trigger, shown with that evaluation's time. The key level is the Call Wall, Put Wall or GEX Top node nearest the SPX context price that could be verified at the time; it is left blank if stale or no snapshot exists. Only evidence in the same direction as the order is listed, along with any conditions that were unconfirmed at the time or whether the direction was opposite. The first-trigger context is never rewritten by merged updates, late backfill pages or new quotes; the Bid/Ask below remains an independent latest follow-up quote.
- **The day's direction log** sits below the direction card on the right. It records standby reasons, price observations and preliminary reads, composite bullish/bearish, neutral and suspected pin changes. After the close it switches to the direction log automatically. As long as the local program is running you can refresh or reopen the page to review it. Restarting the program or rolling into the next ET date clears it. It records only states actually evaluated during this run and never back-fills earlier states.

## When GEX is stale: preliminary read from existing option quotes

This uses only the same-day SPXW two-sided quotes already being fetched; no extra subscription, key or request is needed. When GEX is unavailable and no independent SPX price is available, the implied forward is estimated from Calls and Puts with the same expiry and strike, cross-checked across at least three pairs. Only two-sided quotes within 20 seconds are used. Quote times within and across pairs must be within 5 seconds of each other. Pairs with too wide a range are dropped, and nothing is output if the remaining pairs disagree too much. Only samples with distinct source times accumulate; request time is never treated as market time.

Once the implied price has at least 6 distinct source times spanning 50 seconds with no more than 20 seconds between samples, and the price action also meets the original pattern conditions, it first shows "观察中" (Observing) with a tentative bullish/bearish lean. Only after 75 seconds does it show "方向初判 · 期权隐含价格" (Preliminary direction · option-implied price) under the original rules. If the pattern fails in the meantime, the hint is withdrawn. The implied price is not the SPX index price; the three price sources each accumulate their own samples and are never spliced. Nodes, pinning, the composite score and the near-price contract reference in the top right do not use this estimate.

## Optional: independent SPX price

The double-click launch is unchanged and no new vendor is contacted. The direction card adds separate "价格 / GEX / 成交" (Price / GEX / Trades) statuses, including whether a pattern has formed, why GEX is stale, and up to when trades have been continuously verified.

If you have Massive's **real-time SPX index** entitlement, open CMD in this folder and run `start_nightwatch.cmd --massive-spot`. When the terminal shows **Massive SPX API key**, enter that key, or leave it blank to skip. You can also set `MASSIVE_SPOT_API_KEY` locally beforehand. The program queries Massive's `I:SPX` only during the closing-bell window, independently of Nightwatch. The real-time flag, source update time and regular-trading status of the [index snapshot](https://massive.com/docs/rest/indices/snapshots/indices-snapshot) are checked; delayed plans do not feed the preliminary read.

When Nightwatch GEX is unavailable but the independent price is fresh and a pattern qualifies, only a trend or V/A price read is shown, labelled "GEX 未确认" (GEX unconfirmed); if trades are also missing it adds "成交未确认" (Trades unconfirmed). GEX node breaks, pinning, the composite score and contract references keep waiting for the original data. Samples from the two price sources are never spliced. The preliminary read is withdrawn if the independent source also goes stale.

## How to read the "tail lottery"

- **Trend and reversal.** Uses fresh SPX context prices from the last 150 seconds: at least 6 distinct source times spanning at least 75 seconds. A trend is recognized when three consecutive swings move their highs and lows in the same direction, or when price crosses a nearby GEX node and stays outside it for at least 30 seconds; a V/A is not required first. A V/A requires moves of at least 3 points in each direction, a retracement of at least half the previous leg, and the latest sample still advancing. A single poke or repeated snapshots are not enough. The original node reclaim and 15:50 node rejection rules remain, and holding above or below a node is treated symmetrically.
- **Price-structure preliminary read.** After 15:30, if the trade query is still updating but has pagination gaps, GEX is valid, option quote coverage is at least 50%, and price already meets the trend or V/A conditions, the top right first shows a bullish or bearish price lean labelled "成交未确认" (Trades unconfirmed). The preliminary read shows no rule score, volume surge or near-price reference. Once trades catch up, the composite direction is recalculated and may differ. If quote coverage is insufficient, GEX is stale or trades stop updating, it returns to standby. When pinning conditions are met, overlapping short reversals are not shown as a one-sided read.
- **The direction margin is still 21 points.** A price pattern meeting the strict conditions is worth 25 points; existing same-direction node or reclaim points are deducted from those 25 so one move is not counted twice. Conflicting evidence or an insufficient margin gives neutral. A pattern is labelled only when it agrees with the final direction. A single independent aggregate order, even with multiple updates, cannot set the direction through trade bias alone.
- **Volume is confirmation only.** Counts the added contracts of same-day SPXW aggregated orders observed by this program within ±1% of the current price. The last fully verified whole minute is compared with the median of the previous 3 complete closing-bell minutes. Every baseline minute must have samples, the median must be at least 10 contracts, and the current minute must have at least 50 contracts and reach 1.5× to be flagged. It is not flagged if the program started too late, the baseline is too small or pagination is incomplete. This is neither index volume nor market-wide volume, and the volume surge does not vote on direction.
- **Suspected pin.** Within the latest 5 minutes, at least 180 seconds and 7 distinct source times accumulate while the same positive node persists under positive net GEX. The price range is at most 3.5 points, with at least 3 crossings of the node spread over at least 60 seconds and the last one no more than 90 seconds ago. It is shown only when price is close enough to the node and data is fresh. The top right shows "疑似pin盘" (Suspected pin) and the observed center, with no one-sided reference; it is withdrawn when price leaves the range or data goes stale. This is an intraday observation, not the butterfly hint from the original brief that needs 15:00 and 15:10 data, and it does not predict the settlement price.
- **Near-price reference is separate from large orders.** For a bullish lean, look at the CALL nearest the current price; for bearish, the nearest PUT. Only tracked strikes within 5 points are used, and the slightly in-the-money side wins a tie. If that contract has no quote it is marked "近价报价待更新" (Near-price quote pending). If the current Ask exceeds the reference cap (default $4.00), the original strike is still listed and marked "权利金高于参考上限" (Premium above reference cap) rather than swapped for a cheaper, farther contract. The bid-ask spread is not used to pick direction or filter strikes; invalid, crossed or stale quotes cannot serve as the current price.
- **Closing-bell candidates and distant large orders in one list.** The original large-order conditions are unchanged: same-day SPXW, ATM or OTM at trigger, Ask $0.05–$4.00, and a single estimated aggressive buy of at least 50 contracts or $50,000. Only orders meeting the closing-bell conditions and within 10 points of the current reference price are marked "尾盘候选" (Closing-bell candidate) and shown first in "全部大单" (All large orders); farther ones are marked "较远" (Farther) and stay in the same list. The reference price is, in order, the independent SPX price, the valid GEX context price, then the verified option-implied price. When the reference price or trades are not updated enough, no candidate is marked, but observed records are kept. Expand any row to see the trigger price estimate and the tracked quotes for the same contract.

The price-pattern, pin and volume thresholds are observation rules. Their predictive value has not been validated on the user's real closing-bell data, and the original thresholds are not guaranteed to work in other periods or on other brokers' data. Closing the web page does not stop a manually started collection; press Ctrl+C in CMD to stop. Diagnostics are in `logs\tail-health.log` in the script folder and record only connection and data quality: no market data, trades, directions or keys.

The left and right sides of the ladder are the Call and Put at the same strike, comparable by premium or observed contracts; "—" means this board has no sample on that side.
"尾盘候选" (Closing-bell candidate) and the Call / Put toggles only filter the current list and do not change the direction read. "数据详情" (Data details) at the top right shows Flow row counts, quota and source times.

## First start on Windows

1. Extract everything to a new folder and open the `spx_tail_observer` folder containing this README.
2. Close the old workstation's CMD so port 8765 is not held by the old service. This version does not depend on IB Gateway / TWS.
3. Double-click **start_nightwatch.cmd**. If the dependencies are present it starts directly; otherwise it creates a Python 3.12 virtual environment and installs them.
4. When prompted `Nightwatch API key (hidden, not saved):`, paste your key and press Enter. It is normal that no characters appear.
5. When the server start-up message appears, open **http://127.0.0.1:8765** in your browser.

The package contains no real key. A key entered at the hidden prompt exists only in process memory and is never written to the program, web page, market records or logs.
Check this trial run first. You don't need auto-start, a scheduled task or a change to your computer's clock.

From the command line:

```cmd
.venv\Scripts\python.exe -m observer.app --source nightwatch
```

If the `NIGHTWATCH_API_KEY` environment variable is set, you won't be asked again. Never share commands or screenshots that contain a real key.

## How to tell it is working

- The top shows **夜航社 · 手动** (Nightwatch · Manual) plus a connection status.
- **SPX · GEX 上下文价** (SPX · GEX context price) appears and updates with the market; its source time is in "数据详情" (Data details). It is not an independent index L1 quote.
- In **重点合约报价** (Key contract quotes), each strike shows its Call and Put with bid / ask and source time. Up to 10 same-day SPXW contracts are tracked, and an invalid side is marked separately.
- The Flow round count and rows fetched in "数据详情" (Data details) change, and the strike ladder or leaderboard lists samples observed by this program.
- The feed appears only when the original price range and unusual-order conditions are met. **No alert does not mean no market data**: check the real quotes and Flow counts first.
- The original closing-bell read still outputs a lean only from 15:30 ET to the day's close when data qualifies. "待命" (Standby) during a morning trial run does not affect collection.

It stands by when the market is closed, on holidays or before the calendar is ready. It also stands by when important data is stale or missing. A pure trade-pagination gap pauses the composite read, but a price preliminary read can still be shown when the conditions above are met.
All these reasons are shown on the page; stale data is never disguised as a normal reading.

## Data sources and definitions

| Item | Official endpoint / definition |
|---|---|
| Permissions and quota | `/v1/discover`, per this key's `capabilities_detail`; free |
| Structure and context price | `/v1/derived/dealer-gex/SPX/live`; requires Live GEX capability |
| Contract list, OI, native Greeks | `/v1/options/chain-snapshot/SPX`, exact same-day expiry, paginated |
| Latest quotes for key contracts | `/v1/options/quotes`, up to 10, each checked by `quoted_at` |
| Same-day order flow | `/v1/flow/trades`, `tickers=SPXW`, `kind=order`, same-day expiry |

Docs: [catalog](https://docs.yehangshe.com/api/catalog), [option quotes](https://docs.yehangshe.com/api/domains/options),
[Flow](https://docs.yehangshe.com/api/domains/flow), [quota](https://docs.yehangshe.com/api/quota-and-rate-limits).
Live paths and capabilities are also checked against the official `/v1/openapi.json` and `/v1/discover`, read with the key.

Regular index-ohlc and chain snapshots are not necessarily timely enough. This version verifies Live GEX and per-contract latest quotes separately, and never treats HTTP 200 or request time as proof of real-time data.
The full SPXW root, expiry and strike must all match; SPXW is never silently replaced with SPX. Trading days follow America/New_York.

## Kept and changed

- Unusual trades, the strike leaderboard, GEX and the closing-bell read are kept; key contract quotes get their own panel. Read-only, no orders.
- GEX uses the Top nodes of the platform's Live Dealer GEX. The total is not the simple sum of the five nodes; per-node Call/Put splits are not invented when the API does not provide them.
- Flow consists of aggregated orders, not raw prints. Packages and multi-leg combinations are not treated as single-leg aggressive buys.
- Deduplicated by aggregate_id; on update only the added contracts and premium count. Orders that existed before start-up form the baseline.
- Direction is estimated from the order's NBBO at the time, never back-derived from a later quote; unknown direction stays unknown.
- Flow is read 25 rows per page, serially, with quotes and GEX refreshed first. The most recent unfinished trade segment is continued first; completed segments are joined to earlier pages. When the queue is full, existing pagination continues first and read progress is kept. Direction still verifies trades from the last 10 minutes since this start-up (by the vendor's raw `occurred_at`); while a gap remains in that window, "近 10 分钟未确认" (Last 10 minutes unconfirmed) is shown. Older gaps outside the window no longer block, and observed history is kept. Orders with the same timestamp must still be read in full; an invalid cursor, reversed order or truncation triggers re-verification. The 45-second GEX threshold is unchanged.
- In the closing-bell direction panel, check "成交" (Trades): only "连续核对至 … ET · 近期已确认" (Continuously verified to … ET · recent confirmed) means the trades needed for this round have no gaps and valid times. When "近 10 分钟未确认" (Last 10 minutes unconfirmed) is shown, large orders already received can still be listed below.
- Aggregated samples cannot support raw print-level VOL / PREM multiples, so those two columns are hidden in Nightwatch mode rather than passing sampling noise off as market spikes.
- Backfilled samples from the last 10 minutes count at their real time; orders older than 60 seconds never pose as fresh large orders.
- Up to 10 contracts get key quote tracking; other valid orders still count toward observed volume. Chain pagination does not block quote refreshes for selected contracts.
- Skew is still computed when there are enough quotes. 10 key contracts cannot satisfy the original Charm full-window condition, so Charm explicitly abstains.
- No timed start, exact MM positioning, win-rate percentage, historical replay, full heat-map panel or market database was added.
- All market data stays in memory and is cleared on exit; nothing is written to disk.
- `tail_health` in the local `/api/debug` keeps this process's closing-bell diagnostics. After closing the program, use `logs\tail-health.log` to investigate. Neither diagnostic makes extra market-data requests.

## Trial-run quota

The browser refreshes a read-only local snapshot every second without calling upstream. Background target intervals: GEX about 10 s, contract quotes about 10 s, and when Flow uses REST, the first page is queried about 5 s after a complete round.
After the option chain finishes paginating, it refreshes about every 60 s. When busy, Flow catch-up may fetch a few more pages, still respecting serial request spacing, backoff and the quota cap.

**By default this process uses at most 3000 units.** When it reaches the cap it stops fetching and shows the reason. It also stops if the monthly balance falls below a 100-unit reserve.
This count is not saved across processes and cannot include other programs' usage; a restart resets it, and the monthly balance is calculated by the server.
Quotes are metered per successful contract and Flow per page. Closing the web page does not stop consumption; press Ctrl+C in CMD when you finish.

You can set a smaller budget before starting, for example:

```cmd
set NIGHTWATCH_MAX_UNITS=1000
.venv\Scripts\python.exe -m observer.app --source nightwatch
```

## FAQ

- **Still showing the old IBKR interface:** free port 8765 from the old program, restart the new version and force-refresh the page.
- **Port in use:** add `--port 8767` and open `http://127.0.0.1:8767`.
- **Missing/stale:** check the quote's own source time. Old quotes are never relabelled fresh by request time.
- **Permission error:** the page shows the error code and does not switch to fake data. This version needs Live GEX, latest quotes, option chain and Flow capabilities.
- **Fake-data demo:** `start_demo.cmd` or `--source demo`, clearly labelled synthetic, with no Nightwatch calls.
- **Old IBKR entry:** `--source ibkr --ib-port 4001`; instructions are in [README_IBKR.md](README_IBKR.md).

## Checks

```cmd
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

See VALIDATION.md for verification results and unverified items. Finish a manual trial run first; change the run time only after the trial is confirmed.

## Earlier releases (old upgrade steps for reference only)

### v0.2.1 Quote status fix

Fixed quote status getting stuck as invalid because of a small time offset between the API quotes and the local machine. Receiving and display use the same 2-second tolerance; the real staleness threshold is still 45 seconds.
No quote this round, both sides invalid, abnormal source time and stale are labelled separately; a quote that clearly failed is never restored just because an old price looks recent.
When updating from v0.2, close the old CMD, copy this package's observer folder over the current program's observer folder, then run start_nightwatch.cmd and force-refresh the page. The existing .venv and dependencies are kept and need no reinstall.
v0.2.1 in the top-right corner means the new version is running. Still a manual trial run; no timer added.

### v0.2.2 GEX status explanation

GEX uses the same 2-second offset tolerance as quotes and keeps the 45-second staleness threshold. The GEX panel shows snapshot age and input age separately;
platform status, trading-day mismatch, stale snapshot, stale input and clock offset each get a specific reason. A fresh snapshot does not mean all inputs are fresh; it still stands by when inputs really are stale.
To update, close the old CMD, replace the observer folder with the new one, start and force-refresh the page. No new dependencies, no timer changes.

### v0.2.3 Lower panels and brightness

Removed the global dimming and 55% opacity, and brightened the background, table headers and small text. Trades, leaderboard, GEX and direction observation each show their own status,
so one panel not being ready no longer dims other valid readings. Nightwatch mode hides the unused VOL/PREM multiple columns and removes the 60-second multiple baseline hint.
On standby, the direction shows "—" and all blocking conditions; factors missing data, such as Charm, are folded separately and their current values remain viewable.
GEX "输入年龄" (input age) is renamed "内容年龄" (content age) to match the API freshness metric; it does not claim the age of every underlying input.
This release only changes presentation and status text: the 45-second threshold, standby on insufficient Flow coverage, the 15:30 direction window, request frequency and metering are unchanged.
To update, overwrite the observer folder, restart the program and press Ctrl+F5. No new dependencies.
