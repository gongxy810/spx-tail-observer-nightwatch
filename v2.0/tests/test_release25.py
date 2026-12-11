from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from observer.app import prevent_idle_sleep
from observer.clock import NY
from observer.config import Config
from observer.flow_stream import StreamError
from observer.nightwatch import (
    CHAIN_REFRESH_LOADED,
    Client,
    FLOW_CONFLICT_MAX_RETRIES,
    FLOW_CONFLICT_RETRY,
    NightwatchEngine,
    Service,
    VERSION,
    symbol,
    valid_flow_order,
)
from test_nightwatch import DAY, NOW, engine, iso, order


class Release25Tests(unittest.IsolatedAsyncioTestCase):
    def test_version_bumped(self):
        self.assertEqual(VERSION, "0.2.25")

    def test_above_ask_and_below_bid_sweeps_and_multileg_filter(self):
        e = engine()
        # Above-ask sweep: NBBO 1.90 / 2.00, filled at 2.15 ($12,900 for 60 contracts)
        above_ask = order("sweep-above", contract_symbol=symbol((7405, "C"), DAY), size=60, premium=12900, nbbo_bid_usd=1.9, nbbo_ask_usd=2.0)
        # Below-bid sell: NBBO 1.90 / 2.00, filled at 1.80 ($10,800 for 60 contracts)
        below_bid = order("dump-below", contract_symbol=symbol((7410, "C"), DAY), size=60, premium=10800, nbbo_bid_usd=1.9, nbbo_ask_usd=2.0)
        # Locked 1-tick quote with explicit upstream side="ask"
        locked_buy = order("locked-buy", contract_symbol=symbol((7415, "C"), DAY), size=55, premium=11000, nbbo_bid_usd=2.0, nbbo_ask_usd=2.0, side="ask")
        # Multi-leg & stock-leg must be excluded
        multileg = order("multi-leg", contract_symbol=symbol((7420, "C"), DAY), size=120, premium=24000, leg_count=2)
        stockleg = order("stock-leg", contract_symbol=symbol((7425, "C"), DAY), size=120, premium=24000, contains_stock_leg=True)

        # Multi-leg & stock-leg must pass wire validation (so WS/REST never disconnect)
        # while still being ignored by apply_flow() for directional stats & signals.
        self.assertTrue(valid_flow_order(multileg, DAY))
        self.assertTrue(valid_flow_order(stockleg, DAY))
        self.assertTrue(valid_flow_order(above_ask, DAY))

        e.apply_flow([above_ask, below_bid, locked_buy, multileg, stockleg], NOW)
        self.assertEqual(e.daily[(7405.0, "C")]["buy"], 60)
        self.assertEqual(e.daily[(7410.0, "C")]["sell"], 60)
        self.assertEqual(e.daily[(7415.0, "C")]["buy"], 55)
        self.assertNotIn((7420.0, "C"), e.daily)
        self.assertNotIn((7425.0, "C"), e.daily)
        # Above-ask sweep and locked buy both qualify as large_ask_trade signals
        sig_strikes = {s["strike"] for s in e.signals}
        self.assertIn(7405.0, sig_strikes)
        self.assertIn(7415.0, sig_strikes)
        self.assertNotIn(7410.0, sig_strikes)

        # Streaming a multi-leg/stock-leg row must NOT raise StreamError or kill WS
        e_ws = engine()
        e_ws.cfg.nightwatch_flow_stream = True
        svc = Service(e_ws.cfg, e_ws, AsyncMock())
        svc.day, svc.ready = DAY, True
        svc.stream_event(DAY, "subscribed", (), NOW)
        svc.stream_event(DAY, "flow", [
            dict(multileg, session_date=DAY),
            dict(stockleg, session_date=DAY),
            dict(above_ask, session_date=DAY),
        ], NOW + 1)
        self.assertEqual(e_ws.flow_transport, "stream")
        self.assertNotIn((7420.0, "C"), e_ws.daily)
        self.assertNotIn((7425.0, "C"), e_ws.daily)
        self.assertEqual(e_ws.daily[(7405.0, "C")]["buy"], 60)

    def test_quote_diagnostic_clock_ahead_unpack_and_holiday_pending_index_guard(self):
        e = engine()
        key = (7400.0, "C")
        e.apply_chain([{"contract_symbol": symbol(key, DAY)}], NOW)
        e.apply_quotes(
            {"quotes": [{"contract_symbol": symbol(key, DAY), "bid_usd": 2.0, "ask_usd": 2.2, "quoted_at": iso(NOW)}]},
            NOW,
        )
        # Previously ok quote evaluated at an earlier wall clock (age = -5 < -FUTURE_TOLERANCE)
        diag = e.quote_diagnostic(key, NOW - 5)
        self.assertEqual(diag["status"], "clock_ahead")
        self.assertEqual(diag["label"], "时钟偏差")

        # Pending market index on a weekend / holiday (session["close"] is None) must not crash
        sat = datetime(2026, 11, 21, 15, 45, tzinfo=NY).timestamp()
        e.pending_market_index.append((sat - 1, 7400.0, "live"))
        snap = e.snapshot(sat)
        self.assertFalse(snap["market_open"])

    def test_strike_bias_uses_directional_aggressor_flow_not_blind_call_volume(self):
        gex = {"available": True, "top": [], "regime": "POSITIVE"}
        skew = {"available": False, "rr25": None, "reason": "无样本"}
        charm = {"available": False, "direction": "NEUTRAL", "reason": "弃权"}

        # 1) Pure Call SELL orders on the bid (300 contracts total) -> PUT capped at 20 pts (not 40, never CALL),
        #    so without confirming price/charm/skew evidence, overall direction stays NEUTRAL (20 < 21 margin).
        e = engine()
        e.flow_covered_at = NOW
        e.last_flow_ok = NOW
        sell1 = order("c-sell-1", contract_symbol=symbol((7405, "C"), DAY), size=150, premium=28500, nbbo_bid_usd=1.9, nbbo_ask_usd=2.1)
        sell2 = order("c-sell-2", contract_symbol=symbol((7410, "C"), DAY), size=150, premium=28500, nbbo_bid_usd=1.9, nbbo_ask_usd=2.1)
        e.apply_flow([sell1, sell2], NOW)
        book = e.playbook(NOW, gex, skew, charm, 600, True)
        bias_vote = next(v for v in book["evidence"] if v["name"] == "strike_bias")
        self.assertEqual(bias_vote["side"], "PUT")
        self.assertEqual(bias_vote["points"], 20)
        self.assertEqual(book["direction"], "NEUTRAL")

        # 2) Active Call BUY orders (70 contracts) mixed with 180 midpoint contracts (total 250 >= 200, known 70 >= 50)
        #    -> buy-led CALL earns full 40 pts.
        e_buy = engine()
        buy1 = order("c-buy-1", contract_symbol=symbol((7405, "C"), DAY), size=35, premium=7350, nbbo_bid_usd=1.9, nbbo_ask_usd=2.1)
        buy2 = order("c-buy-2", contract_symbol=symbol((7410, "C"), DAY), size=35, premium=7350, nbbo_bid_usd=1.9, nbbo_ask_usd=2.1)
        mid_bg = order("mid-bg", contract_symbol=symbol((7415, "C"), DAY), size=180, premium=36000, nbbo_bid_usd=1.9, nbbo_ask_usd=2.1)
        e_buy.apply_flow([buy1, buy2, mid_bg], NOW)
        b_buy = e_buy.playbook(NOW, gex, skew, charm, 600, True)
        v_buy = next(v for v in b_buy["evidence"] if v["name"] == "strike_bias")
        self.assertEqual(v_buy["side"], "CALL")
        self.assertEqual(v_buy["points"], 40)
        self.assertEqual(b_buy["direction"], "CALL")

        # 3) Tied active buys (100 C buy vs 100 P buy) where Call SELL (80) breaks the tie -> sell-led PUT capped at 20 pts.
        e_tie = engine()
        e_tie.apply_flow([
            order("tie-cb1", contract_symbol=symbol((7405, "C"), DAY), size=50, premium=10500, nbbo_bid_usd=1.9, nbbo_ask_usd=2.1),
            order("tie-cb2", contract_symbol=symbol((7410, "C"), DAY), size=50, premium=10500, nbbo_bid_usd=1.9, nbbo_ask_usd=2.1),
            order("tie-pb1", contract_symbol=symbol((7395, "P"), DAY), size=50, premium=10500, nbbo_bid_usd=1.9, nbbo_ask_usd=2.1),
            order("tie-pb2", contract_symbol=symbol((7390, "P"), DAY), size=50, premium=10500, nbbo_bid_usd=1.9, nbbo_ask_usd=2.1),
            order("tie-cs1", contract_symbol=symbol((7415, "C"), DAY), size=40, premium=7600, nbbo_bid_usd=1.9, nbbo_ask_usd=2.1),
            order("tie-cs2", contract_symbol=symbol((7420, "C"), DAY), size=40, premium=7600, nbbo_bid_usd=1.9, nbbo_ask_usd=2.1),
        ], NOW)
        b_tie = e_tie.playbook(NOW, gex, skew, charm, 600, True)
        v_tie = next(v for v in b_tie["evidence"] if v["name"] == "strike_bias")
        self.assertEqual(v_tie["side"], "PUT")
        self.assertEqual(v_tie["points"], 20)

        # 4) Single Call SELL aggregate must NOT vote alone
        e2 = engine()
        e2.apply_flow([sell1], NOW)
        e2.apply_flow([order("c-sell-1", contract_symbol=symbol((7405, "C"), DAY), size=260, premium=49400, nbbo_bid_usd=1.9, nbbo_ask_usd=2.1)], NOW + 1)
        b2 = e2.playbook(NOW + 1, gex, skew, charm, 599, True)
        v2 = next(v for v in b2["evidence"] if v["name"] == "strike_bias")
        self.assertEqual(v2["points"], 0)

        # 5) Pure UNKNOWN midpoint prints >= 200 contracts should not fabricate directional vote
        e3 = engine()
        mid1 = order("mid-1", contract_symbol=symbol((7405, "C"), DAY), size=150, premium=30000, nbbo_bid_usd=1.9, nbbo_ask_usd=2.1)
        mid2 = order("mid-2", contract_symbol=symbol((7410, "C"), DAY), size=150, premium=30000, nbbo_bid_usd=1.9, nbbo_ask_usd=2.1)
        e3.apply_flow([mid1, mid2], NOW)
        b3 = e3.playbook(NOW, gex, skew, charm, 600, True)
        v3 = next(v for v in b3["evidence"] if v["name"] == "strike_bias")
        self.assertIsNone(v3["side"])
        self.assertEqual(v3["points"], 0)

    async def test_chain_snapshot_uses_long_refresh_interval_once_today_loaded(self):
        e = engine()
        calls = []

        def handler(request):
            calls.append(request.url.path)
            return httpx.Response(
                200,
                json={
                    "data": {
                        "expiration": DAY,
                        "contracts": [
                            {"contract_symbol": symbol((7400, "C"), DAY), "open_interest": 100},
                            {"contract_symbol": symbol((7400, "P"), DAY), "open_interest": 100},
                        ],
                    },
                    "_meta": {"next_cursor": None},
                },
            )

        c = Client("fixture", transport=httpx.MockTransport(handler))
        self.addAsyncCleanup(c.close)
        s = Service(e.cfg, e, c)
        s.ready, s.day = True, DAY
        s.due.update(gex=NOW + 120, quotes=NOW + 120, flow=NOW + 120, chain=0)

        # First complete load immediately schedules the 900s (15m) refresh interval
        with patch("observer.nightwatch.time.time", return_value=NOW):
            await s.step(NOW)
        self.assertEqual(e.chain_date, DAY)
        self.assertEqual(s.due["chain"], NOW + CHAIN_REFRESH_LOADED)

    def test_prevent_idle_sleep_windows_and_macos(self):
        fake_kernel = MagicMock()
        fake_windll = MagicMock(kernel32=fake_kernel)
        with patch("observer.app.sys.platform", "win32"), patch("observer.app.ctypes.windll", fake_windll, create=True):
            with prevent_idle_sleep():
                fake_kernel.SetThreadExecutionState.assert_called_once_with(0x80000001)
            self.assertEqual(fake_kernel.SetThreadExecutionState.call_count, 2)
            self.assertEqual(fake_kernel.SetThreadExecutionState.call_args[0][0], 0x80000000)

        fake_proc = MagicMock()
        with patch("observer.app.sys.platform", "darwin"), patch("observer.app.subprocess.Popen", return_value=fake_proc) as popen:
            with prevent_idle_sleep():
                args = popen.call_args[0][0]
                self.assertEqual(args[:3], ["/usr/bin/caffeinate", "-i", "-w"])
            fake_proc.terminate.assert_called_once()
            fake_proc.wait.assert_called_once()

    async def test_stream_worker_logs_loss_and_retries_4409_after_cooldown(self):
        e = engine()
        e.cfg.nightwatch_flow_stream = True
        client = AsyncMock()
        client.flow_token.return_value = "tok-fixture"
        sleeps = []

        async def fake_sleep(seconds):
            sleeps.append(seconds)

        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "tail-health.log"
            svc = Service(e.cfg, e, client, run_log=log_path)
            svc.day, svc.ready = DAY, True
            with (
                patch("observer.nightwatch.time.time", return_value=NOW),
                patch("observer.nightwatch.receive_flow", side_effect=StreamError("同账户已有 Flow 连接", stop=True)),
                patch("observer.nightwatch.asyncio.sleep", side_effect=fake_sleep),
            ):
                await svc.stream_worker()

            # Initial attempt + FLOW_CONFLICT_MAX_RETRIES cooldown retries, then clean exit
            self.assertEqual(client.flow_token.await_count, FLOW_CONFLICT_MAX_RETRIES + 1)
            self.assertEqual(len(sleeps), FLOW_CONFLICT_MAX_RETRIES)
            self.assertTrue(all(FLOW_CONFLICT_RETRY <= s <= FLOW_CONFLICT_RETRY + 1.0 for s in sleeps))
            self.assertEqual(e.flow_stream_note, "同账户已有 Flow 连接 · 继续 REST")
            lines = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(lines), FLOW_CONFLICT_MAX_RETRIES + 1)
            self.assertTrue(all(r["event"] == "flow_stream_lost" and r["code"] == "同账户已有 Flow 连接" for r in lines))
