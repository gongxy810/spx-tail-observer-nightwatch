[English](VALIDATION.md) | [简体中文](VALIDATION_ZH.md)

> English translation of the author's original Chinese notes ([VALIDATION_ZH.md](VALIDATION_ZH.md)).

# v0.2.18 Optional Flow WebSocket

- 97 local Python tests pass. Mock responses verify the short-lived credential, filtered subscription, JSON heartbeat, incremental updates of repeated orders, the REST first-page hand-over before and after subscribing, polling stopping during normal push, backfill after disconnect, resync, and fallback without permission.
- The offline web page verifies the "推送中" (Pushing), "部分样本" (Partial sample) and REST fallback states; the twelve mock scenarios and direction log still open. Quotes, GEX request pacing and closing-bell rules are unchanged.
- No real key was used and the live Nightwatch WebSocket was not connected; plan, real data completeness and first-time install on Windows must be confirmed in a real environment.

# v0.2.17 Three-column closing-bell workstation

- 89 local Python tests pass. New synthetic samples cover the last 5 minutes, context price ±10 points, separate Call/Put, unknown premium excluded from the net, and the partial-sample and close states.
- Offline interaction checks pass: clicking a large order highlights the matching ladder row and the correct quote side, switching filters clears a lost focus, trade gaps are marked "部分样本" (Partial sample), and the close switches to the direction log. The desktop first-screen layout was checked in a browser.
- The preview sends no market-data requests. Not re-run on live data; direction thresholds, unusual-order logic, API requests and quota are unchanged.

# v0.2.16 Unusual-order context and daily direction log

- 88 Python tests pass. Synthetic data verifies that late orders take only the evaluation before the first trigger, later merges don't change the first context, stale GEX no longer marks key levels, direction changes are kept at the close, and the ET date roll resets.
- The offline page verifies large orders expand to show key level, same-direction evidence, confirmation status and independent follow-up quotes; a simulated close expands the history automatically. The preview requests no external data.
- Not re-run on live data. Direction logic, unusual-order conditions, trade catch-up, API quota and request pacing are all unchanged.

# v0.2.15 Trade catch-up fills the most recent gap first

- 85 local tests pass. Simulated trade pagination fills the most recent segment first; when the queue is full, the existing cursor continues and read progress is kept. Once newer segments are complete they join backward; while a gap remains in the window it keeps standing by and is not promoted to a composite direction early.
- Verified that orders at the same instant must be read in full, earlier cursors are skipped only when read pages strictly cross the rolling-window boundary, and the verification-complete time still comes from the latest verified first page. Data sources, request spacing, quota and closing-bell thresholds are unchanged.
- Tests use synthetic responses; no live data. If trade growth still outpaces how fast the vendor API can be paged, it stays marked unconfirmed; catching up every round at peak is not guaranteed.

# v0.2.14 Merged closing-bell candidates and large orders

- 11 synthetic frames check the existing direction display, including trend, V/A, suspected pin, standby and price preliminary read.
- Verified that candidates and farther unusual orders share one list with one row per trade event; exactly 10 points from the reference is still a candidate, and beyond that the row is kept and updated to "较远" (Farther).
- Verified filters, expanding follow-up quotes, quotes older than the trigger, no usable reference price and connection loss. The simulations and checks requested no live data; real market effectiveness is unverified.

# v0.2.13 Pattern observation and near-price unusual orders

- 83 Python tests and 11 web mock scenarios pass. With qualifying quotes and a pattern meeting the original conditions, the implied price can show "observing" at 50 seconds and the preliminary read only if still qualifying at 75 seconds; it is withdrawn when the pattern fails. Composite direction and the original trade rules are unchanged.
- Verified that unusual orders beyond 10 points don't take the bottom-right candidate slot, exactly 10 points is kept, the full unusual-order list is still viewable, manual follow-up moving out of range is labelled, and near-price filtering pauses when the reference price cannot be confirmed. Not verified in a live closing bell.

## v0.2.12 Price preliminary read from existing Nightwatch quotes

- 81 Python tests and 10 web mock scenarios pass. When GEX content is stale and trades unconfirmed, two-way trend and V/A are recognized from qualifying same-source option quotes alone. Stale data, missing legs, unsynchronized quotes, too-wide spreads, too much disagreement across strike estimates or repeated source times cannot produce a valid preliminary read.
- No new vendor requests. The user's live diagnostics have no paired per-print quotes, so live hit rate cannot be verified from them; not re-run on live data.

## v0.2.11 Price separated from GEX

- Adds an optional independent Massive SPX price, queried only during the closing bell. Synthetic responses verify timestamps, the real-time flag, ticker matching, withdrawal on staleness, rate-limit backoff, and price-only trend and V/A when GEX is unavailable; node-based judgment and pin are not enabled, and no composite score is computed. No real account connected; actual entitlement and latency unverified.
- 78 Python tests and 9 offline web scenarios pass. The direction card shows price conditions, GEX status and trade verification progress separately; old preliminary reads are cleared when the browser disconnects.

## v0.2.10 Trade catch-up scope

- In the user's diagnostics for 15:39:07–15:59:59 ET on 2026-11-23, all 191 observation points had trade gaps; the last complete progress stopped around 15:43:45. Trades kept coming back. Of 101 distinguishable GEX requests, 60 were already more than 45 seconds old on arrival. Page catch-up and GEX staleness are two separate problems; the GEX threshold is not lowered.
- 74 Python tests and 8 web mock scenarios pass. Verified that old segments stop blocking once they roll out of the last 10 minutes, gaps and same-timestamp orders inside the window are still verified page by page, the boundary of recent trades follows the vendor's sort field, and cursor errors never fake progress. The modified pagination has not been re-run in a live closing bell.

## v0.2.9.1 Standby hint refresh

- Simulated continuous standby in the closing bell: first because of insufficient quote coverage, then quotes recover to 10/10 while trades are still paging. The yellow bar on the page promptly changes to the current trade-paging reason. The existing 8 preview scenarios are kept; backend unchanged.

## v0.2.9 Price-structure preliminary read

- Python 3.12: 71 tests pass. With trade pagination gaps, up/down trend and V/A shapes can each give a price preliminary read on their own while the composite direction stays on standby; once caught up, the full factors recalculate and can switch to a neutral that differs from the preliminary read. No one-sided preliminary read is given when trades, GEX or quotes are stale, when disconnected, outside the window, with an insufficient pattern, or when the pattern overlaps pinning.
- 8 synthetic scenarios run in the web page confirm the preliminary read is labelled "成交未确认" (Trades unconfirmed), hides the rule score and near-price reference, and keeps actual unusual orders; after trades catch up the composite read resumes, and the preliminary read is cleared when GEX goes stale or the connection drops. No real key or market-data request was used; not re-run in a live closing bell.

## v0.2.8 Market structure, near-price reference and Flow pagination

- Python 3.12: 68 tests pass. Covers up/down trends (no pullback needed), breaks that stay outside above/below, V/A follow-through on both sides vs. a single spike, pin and leaving the range, stale and repeated source snapshots, missing quote updates and dedup of a single large order. The strike of a raw unusual order and the near-price reference can be opposite. A near-price ask crossing the cap only triggers a price label; a stale quote is never treated as overpriced.
- Volume compares equal-length closing-bell periods over the same completed sample range. Balanced CALL/PUT stays neutral even with a volume surge; repeated increments of a single aggregate order never cast a direction vote alone. Overlap between a price pattern and existing same-direction node evidence is not double-counted.
- Old and new collectors received the same synthetic set of 565 independent orders and both ingested all without duplicates. In a simulation with one Flow request opportunity every 3 seconds, the new version reached full coverage in 25 requests / 72 seconds versus 26 / 75 for v0.2.7.2. In another scenario with only 18 orders both versions needed one request. Real latency and quota savings depend on orders and network at the time; no live speed-up ratio can be inferred from this.
- The packaged page was actually executed in a browser DOM: six offline scenarios make no external data requests, distinguish direction from option type, and following a distant PUT doesn't change a bullish near-price CALL; verified above-cap, pinning, clear on disconnect, no fetching from background tabs, and restoring the current state. No key or live data used; not verified in a real Windows closing bell.

## v0.2.7.2 Closing-bell trade catch-up

- 58 Python tests pass. Simulated 451 consecutive orders, 19 pages and 60 seconds of catch-up, confirming paging continues past the old limit; new unusual orders at the head are captured immediately, but the last unverified segment is never treated as complete data. The gap is cleared once the next round catches up, with each order counted once.
- Verified that wrong or repeated cursors restart catch-up from confirmed progress; existing tests still cover GEX being refreshed first during catch-up and direction output once data is complete. Quote and GEX checks, manual collection hours, scoring and the quota cap are kept.
- Offline responses used; no live data requested and not run on Windows.

## v0.2.7.1 Run log

- 57 Python tests pass. Simulated missing closing-bell trades and stale GEX verify the log is readable after the process exits and that another start doesn't overwrite the previous record. Confirmed the log contains no key, raw vendor error text, quotes, scores or direction reads.
- No upstream requests, no change to collection or judgment rules, and the program was not started on the user's computer.

## v0.2.7 Closing-bell collection fix

- 56 Python tests pass. Simulated continuing to later pages after more than 75 trades, including orders with the same timestamp as old progress, old trades backfilled, and GEX refreshing between pages. Once caught up the top right can output a direction; if not caught up, an earlier gap is not treated as recovered even if the next round has lighter trades.
- Verified recovery from invalid trade and option-chain cursors, dedup, and that a Live GEX 304 does not reset content age. New diagnostics exist only in the current process.
- Offline responses used; no market-data quota consumed. Not re-run on Windows or in a live closing bell.

## v0.2.6.1 Option-chain pagination fix

- Simulated the vendor returning the `VALIDATION_ERROR` from the screenshot on page two, verifying the old cursor and incomplete page cache are discarded, it waits the vendor-specified time, re-requests page one, then pages with the new cursor. Option-chain requests don't reuse another page's ETag. The hint is cleared after success.
- 52 Python tests pass; no live data requested.

## v0.2.6 Closing-bell direction trial verification

- 51 Python tests pass. Checked separate scoring of a shallow node touch vs. a ≥3-point reclaim, the 15:50 time limit, the 180-second time limit, dedup of price-order and time samples, reference contract direction and quote freshness.
- The web page was verified with offline synthetic data and local request stubs: PUT → neutral → CALL, direct PUT → CALL, repeated same-direction snapshots, trade coverage gaps, page disconnect and recovery, background tab recovery, old program restart, and candidate clicks not changing direction.
- The bundled offline replay is generated from synthetic inputs to the Nightwatch engine and sends no requests; this verification consumed no Nightwatch quota. Not re-tested on Windows or the live market.
- Background collection logic, request frequency and manual start are unchanged. The direction hint is generated by the visible page comparing snapshots; there are no background alerts, sounds or sending logic.

## v0.2.5 verification record

Verified with synthetic snapshots and a local DOM; no real key used and no requests sent to Nightwatch. This update does not change background detection, time gates or scan frequency. 47 backend tests and the original five-panel interaction regression all pass.

- Both the local page and the preview list the lottery as the first panel. In the synthetic sample, the SPXW 7,020 CALL at 15:47:29 ET shows a $2.84 trigger estimate and 120 contracts, with later simulated Bid / Ask of $2.82 / $2.97. Flow has a gap, so the original-rule direction is still standby.
- Verified the 15:30 moment, before the window and merging across it, the previous trading day, future times, wrong signal types, failing price and thresholds, no candidates, and the display after the close.
- Verified pinned view and follow-latest, clicks not fetching new data, and that different expiry/C-P/root, stale/crossed quotes and quotes older than the trigger never pose as follow-up quotes or P&L. Cleared on disconnect and rebuilt from a new snapshot on recovery.
- Order samples are distinguished from the original direction: with partial trade coverage there can be an observed candidate but no direction; neutral, same direction with matching reference, invalid GEX and interrupted trade source are each handled separately. No entry price, take-profit, stop-loss or win-rate model was added.

## v0.2.4 Workstation UI verification

This update changes the main page and offline preview; the program still uses v0.2.3 collection and judgment logic. No real key used and no vendor market-data requests sent.

- Regression run of Python unit tests: 47 pass. The main page is still read from disk by the original program on every request, so the HTML can be replaced on v0.2.3 and force-refreshed.
- The scripts of the official main page and the standalone preview were executed in a DOM with synthetic snapshots: five panels, strike C/P pairing, sides with no samples, five two-sided quotes, and GEX nodes drawn by sign all pass. There is no time-series chart.
- Checked 12 combinations of four statistics windows and three leaderboard sorts, plus the trade Call/Put filter. Filters don't request new snapshots; the official page uses the existing local API, and the offline preview makes zero network requests.
- Independently checked stale GEX with normal quotes, a single invalid quote, incomplete Flow, outside the window, page disconnect and recovery. On standby or disconnect the direction score is empty; no usable reference contract is kept when the page disconnects.
- This is a data and UI logic check, not a visual acceptance on a real Windows desktop browser. Use the bundled offline preview to check layout and scaling on your screen.

## Manual trial records for v0.2.3 and earlier

Updated 2026-11-18 (Hong Kong time; the live data check corresponds to November 17 ET). Scope: Nightwatch market-data integration, background calculation, read-only web page. No timed start added, and the original Playbook time gate is unchanged.

## Passed

- Isolated Python 3.12 environment: `python -m unittest discover -s tests -q`, **47 pass**, none skipped.
- The original 26 checks are kept. New coverage: exact SPXW root and expiry, source times must carry a time zone, aggregate order dedup and increments,
  pre-start order baseline, Package exclusion, rejecting crossed/future times, stale and missing quotes not inheriting real-time status, clearing across days.
- Verified that up to 10 key quotes move with price, platform GEX doesn't fake per-node Call/Put splits, and gaps force standby.
- HTTP is read-only, non-local hostnames are rejected, the key never appears in snapshot/debug/health endpoints or the config repr, and upstream error text is also redacted.
- Requests don't follow redirects and never forward the key to other hosts; batches are metered per successful contract; 304/202 aren't counted; it stops when this run's budget is used up.
- No data is fetched on weekends; collection can start on weekday mornings, with no new 15:30 collection gate.
- Browserless DOM checks: Nightwatch quote card, API counts, native GEX labels, demo isolation, stale and page-disconnected states all pass.
- Python source syntax check passes. UI verification uses synthetic data; no real market data was saved as test fixtures.

## Live market-data integration trial (v0.2 record; this fix round consumed no further quota)

Limited read-only requests were made to the official API with a user-authorized key. The key entered the process only via hidden input and was not written to files, code or logs.

- Entitlement check passed: latest quotes, option chain, Flow and Live Dealer GEX are all enabled.
- The FastAPI/Uvicorn server was actually started and the main page and snapshot were read over HTTP, not just individual HTTP endpoints.
- No web request was made in the first 10 seconds after start, and the background still completed data collection independently, proving the browser is not the scan switch.
- Final 35-second integration check: valid bid/ask for 10 key contracts updated continuously, and GEX source price age was about 4–14 seconds.
- 225 rows of aggregated order responses were received; after dedup and start-up baseline, this run's observed total was 580 contracts. This is **sampled observed volume, not complete market volume**.
- This round metered 45 units. Monthly cost cannot be extrapolated from this single number, given different trial results and other programs' usage.
- `data_connection_ready=true`: quotes, GEX and trade samples really entered the app; no API errors.
- `flow_gap=true`, `healthy=false`, Playbook=STAND_BY: 3 pages per round still had coverage gaps, so **full strategy acceptance did not pass**; safety conditions were not loosened to fake a pass.
- After the test the server and HTTP client were shut down, with no further background polling.

## Problems found and fixed in the live trial

1. The environment used a SOCKS proxy and the original HTTP dependency lacked socksio: added `httpx[socks]`, and the launcher also checks for it.
2. The Flow endpoint actually returns at most 25 rows per page, a limit not listed in the public OpenAPI parameters: corrected to 25 based on the server's explicit parameter error, with a targeted check added.
3. The earlier "is the full strategy ready" could not replace "is market data connected": they are now shown separately, but the strategy still stands by when there are gaps.
4. Aggregated sampling cannot support raw print-level volume/premium multiples: those multiples are paused, keeping only the observed large-order condition hint.

Direction output was never made available by lowering disconnect/freshness/completeness requirements.

## Unverified and limits

- The user's screenshots confirmed the old version runs on their Windows machine with valid quotes; this v0.2.3 automated check ran on Linux/Python 3.12, and the new version was not operated on the user's Windows computer.
- Not verified: a full continuous 30-minute closing bell, throughput in extreme markets, full tick coverage, or the full strategy's effectiveness.
- Flow at up to 75 rows per round may miss other orders. Raw tick scanning and the original 1/5/10-second multiples cannot be guaranteed as-is under this sampling.
- No automatic timer, auto-login, auto-start, database, market-data files or automated trading was added.
- The GEX price is the platform's structural context price, not an independent index L1; regular index-ohlc and chain snapshots are never passed off as latest quotes.
- Charm abstains because the 10-key-contract window is insufficient; exact market-maker positions are not faked.
- The original IBKR mode is kept for compatibility; its existing real-connection limits are in [VALIDATION_IBKR.md](VALIDATION_IBKR.md) and [README_IBKR.md](README_IBKR.md).

Conclusion of this delivery: **manual start and live market-data integration passed; full trade coverage and strategy output still have explicit limits.**

## v0.2.1 Quote status regression

- First reproduced the failure on the unfixed source: a quote arriving 1 second ahead of the local clock, actually only 6 seconds old 7 seconds later, still had 0 coverage.
- After the fix that quote is valid; receiving and display use the same 2-second tolerance. The real 45-second staleness threshold was not extended.
- An explicit unavailable is still invalid; real-time status is not restored even if the retained last quote is only 6 seconds old.
- 8 seconds ahead is still rejected and clearly labelled as clock offset; 46 seconds behind is still rejected and labelled stale.
- 45 unit/HTTP checks pass and synthetic-data DOM checks pass. Direction was never produced by loosening trade-coverage conditions.

## v0.2.2 GEX tolerance and diagnostics regression

First reproduced GEX being wrongly marked unavailable when its source time was 1 second ahead of the local clock, then unified it to the same 2-second tolerance; the 45-second threshold was not extended.
A new regression ensures a fresh snapshot with 60-second-old input is still unavailable, showing input age and an explicit reason. All 47 checks pass.
This round's single read-only GEX check returned HTTP 200, platform status fresh, snapshot about 0.6 s and input about 30 s; this does not prove all inputs were fresh on the user's machine at the same moment.
The standby-on-insufficient-Flow-coverage condition was not changed, and no automatic timer was added.

## v0.2.3 Lower panels and brightness verification

- 47 Python unit/HTTP checks pass; new assertions confirm the status text doesn't change standby on Flow gaps, the pre-market window limit or GEX staleness.
- Synthetic-data DOM checks pass: valid quotes with stale GEX, partial trade coverage, no condition hints, existing condition hints, active direction, page disconnect, demo compatibility.
- Each panel's computed style is opacity=1, filter=none; Nightwatch hides unused multiple columns, the standby score shows a dash, and multiple blocking reasons are listed.
- Static contrast of small-text primary color against header/panel background is about 6.36:1; errors are not expressed by global dimming.
- On page disconnect, each status bar notes it is frozen, and the score and reference contract are hidden.
- A Chromium screenshot attempt in this environment hit a process Unix-socket permission limit, so real browser screenshots and visual layout acceptance were not completed; DOM checks were not treated as Windows visual verification.
- This round called no live market-data API and consumed none of the user's quota; thresholds, request frequency, time gates and metering were not changed.
