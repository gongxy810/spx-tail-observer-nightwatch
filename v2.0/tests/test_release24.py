from datetime import datetime
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import httpx

from observer.clock import NY
from observer.flow_stream import StreamError
from observer.market_stream import receive_market
from observer.nightwatch import CHAIN_PATH, FLOW_PATH, GEX_PATH, Client, ProviderError, Service, symbol
from observer.session_archive import CLOSE_GRACE, SessionArchive
from test_nightwatch import DAY, NOW, engine, iso, order


CLOSE = datetime.fromisoformat(DAY+'T16:00:00').replace(tzinfo=NY).timestamp()


class HttpRecoveryTests(unittest.IsolatedAsyncioTestCase):
    def test_gex_keeps_numeric_nodes_and_rejects_broken_summary_before_replacement(self):
        e = engine()
        frame = {**e.native, "strikes": [None, {"strike_usd": "7405", "net_gex_usd": "-123"}]}
        e.apply_gex(frame, {"data_freshness_seconds": 0}, NOW)
        gex = e.snapshot(NOW)["gex"]
        self.assertTrue(gex["available"])
        self.assertEqual((gex["top"][0]["strike"], gex["top"][0]["net"]), (7405, -123))
        with self.assertRaisesRegex(ProviderError, "INVALID_GEX"):
            e.apply_gex({**frame, "summary": "invalid"}, {}, NOW+1)
        self.assertIs(e.native, frame)

    async def test_html_throttle_still_sets_shared_backoff(self):
        requests = []

        def response(request):
            requests.append(request)
            return httpx.Response(429, text="<html>try again</html>", headers={"Retry-After": "90"})

        client = Client("fixture", transport=httpx.MockTransport(response))
        self.addAsyncCleanup(client.close)
        with self.assertRaises(ProviderError) as caught:
            await client.get(GEX_PATH)
        self.assertEqual((caught.exception.code, caught.exception.retry), ("HTTP_429", 90))
        with self.assertRaisesRegex(ProviderError, "RATE_BACKOFF"):
            await client.get(FLOW_PATH)
        self.assertEqual(len(requests), 1)

    async def test_html_auth_failure_stops_startup_requests(self):
        e = engine()
        client = Client("fixture", transport=httpx.MockTransport(
            lambda _: httpx.Response(401, text="<html>unauthorized</html>")))
        self.addAsyncCleanup(client.close)
        service = Service(e.cfg, e, client)
        with patch("observer.nightwatch.time.time", return_value=NOW):
            await service.step()
        self.assertTrue(service.blocked)
        self.assertFalse(e.connected)
        self.assertIn("HTTP_401", e.status_note)

    async def test_gex_rejected_by_source_time_is_fetched_again(self):
        e = engine()
        frame = {**e.native, "snapshot_at": iso(NOW+8), "spot_usd": 7404}
        requests = []

        def response(request):
            requests.append(request.headers.get("if-none-match"))
            if requests[-1] == '"ahead"':
                return httpx.Response(304)
            return httpx.Response(200, headers={"ETag": '"ahead"'}, json={
                "data": frame, "_meta": {"data_freshness_seconds": 0}})

        client = Client("fixture", transport=httpx.MockTransport(response))
        self.addAsyncCleanup(client.close)
        service = Service(e.cfg, e, client)
        with patch("observer.nightwatch.time.time", return_value=NOW):
            with self.assertRaisesRegex(ProviderError, "INVALID_GEX_TIME"):
                await service.run_job("gex", NOW)
        for offset in (9, 10):
            client.next_send = 0
            with patch("observer.nightwatch.time.time", return_value=NOW+offset):
                await service.run_job("gex", NOW+offset)
        self.assertEqual(requests, [None, None, '"ahead"'])
        self.assertEqual(e.spot, 7404)
        self.assertEqual(e.native_received, NOW+9)

    async def test_repeated_chain_cursor_restarts_instead_of_requerying(self):
        e = engine()
        cursors = []

        def response(request):
            self.assertEqual(request.url.path, CHAIN_PATH)
            cursors.append(request.url.params.get("cursor"))
            return httpx.Response(200, json={
                "data": {"expiration": DAY, "contracts": [{"contract_symbol": symbol((7400, "C"), DAY)}]},
                "_meta": {"next_cursor": "repeat" if len(cursors) <= 2 else None}})

        client = Client("fixture", transport=httpx.MockTransport(response))
        self.addAsyncCleanup(client.close)
        service = Service(e.cfg, e, client)
        service.ready, service.day = True, DAY
        service.due = dict.fromkeys(("gex", "quotes", "flow"), NOW+120)
        for offset in (0, 1, 2, 70):
            client.next_send = 0
            with patch("observer.nightwatch.time.time", return_value=NOW+offset):
                await service.step()
        self.assertEqual(cursors, [None, "repeat", None])
        self.assertIsNone(service.chain_cursor)
        self.assertNotIn("chain", e.provider_errors)

    async def test_unusable_flow_cannot_certify_coverage_and_valid_page_recovers(self):
        e = engine()
        frames = iter(([order("", when=NOW+1), order(when=NOW)], [order(when=NOW)]))
        client = Client("fixture", transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json={"data": next(frames), "_meta": {"next_cursor": None}})))
        self.addAsyncCleanup(client.close)
        service = Service(e.cfg, e, client)
        with patch("observer.nightwatch.time.time", return_value=NOW):
            with self.assertRaisesRegex(ProviderError, "INVALID_FLOW_ROWS"):
                await service.flow_page(NOW)
        self.assertIsNone(e.flow_covered_at)
        self.assertTrue(e.flow_gap)
        self.assertEqual(e.daily[(7405, "C")]["volume"], 60)
        client.next_send = 0
        with patch("observer.nightwatch.time.time", return_value=NOW+5):
            await service.flow_page(NOW+5)
        self.assertEqual(e.daily[(7405, "C")]["volume"], 60)
        self.assertFalse(e.flow_gap)

    async def test_inflight_rest_flow_at_close_only_archives_eligible_orders(self):
        e = engine()
        e.started_at = CLOSE-60
        e.apply_gex({**e.native, "snapshot_at": iso(CLOSE-.5)}, {"data_freshness_seconds": 0}, CLOSE-.5)
        rows = [order("post", when=CLOSE+1, session_date=DAY), order("late", when=CLOSE-1, session_date=DAY)]
        client = Client("fixture", transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json={"data": rows, "_meta": {"next_cursor": None}})))
        self.addAsyncCleanup(client.close)
        with TemporaryDirectory() as folder:
            e.archive = SessionArchive(folder, e.session, e.started_at, e.run_id, "fixture")
            service = Service(e.cfg, e, client)
            with patch("observer.nightwatch.time.time", return_value=CLOSE+2):
                await service.flow_page(CLOSE-1.5)
            self.assertFalse(e.daily)
            self.assertFalse(e.signals)
            self.assertIsNone(e.flow_covered_at)
            await e.archive.tick(CLOSE+CLOSE_GRACE)
            with ZipFile(e.archive.output) as package:
                stored = [json.loads(line)["data"]["aggregate_id"]
                          for line in package.read("observations.jsonl").splitlines()]
            self.assertEqual(stored, ["late"])


class MarketRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_unsubscribe_ack_cannot_freeze_quote_rotation(self):
        sent = []
        first, second = symbol((7400, "C"), DAY), symbol((7405, "C"), DAY)
        wanted = {first}
        elapsed = 0

        class Wire:
            subprotocol = "dataplus-v1"

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                pass

            async def send(self, raw):
                sent.append(json.loads(raw))

            async def recv(self):
                nonlocal elapsed
                elapsed += 1
                if elapsed == 1:
                    return '{"type":"hello"}'
                if elapsed == 2:
                    wanted.clear()
                    wanted.add(second)
                    return json.dumps({"type":"subscribed", "channel":"option-quotes", "contracts":[first]})
                if elapsed >= 35:
                    raise StreamError("fixture reached end without recovering")
                return '{"type":"ping"}'

        with self.assertRaisesRegex(StreamError, "退订确认超时") as caught:
            await receive_market("fixture", lambda: wanted, lambda _: None,
                                 connect=lambda *a, **kw: Wire(), clock=lambda: elapsed)
        self.assertFalse(caught.exception.stop)
        self.assertTrue(any(m["type"]=="unsubscribe" and m["contracts"]==[first] for m in sent))

    def test_delayed_rest_quote_and_clock_error_recovery(self):
        e = engine()
        e.market_connected = e.cfg.nightwatch_market_stream = True
        key = (7400, "C")
        ticker = symbol(key, DAY)
        e.apply_chain([{"contract_symbol": ticker}], NOW)

        def quote(at, bid=2):
            return {"contract_symbol": ticker, "bid_usd": bid, "ask_usd": bid+.2, "quoted_at": iso(at)}

        e.apply_quotes({"quotes": [quote(NOW)]}, NOW, expected={key})
        e.apply_quotes({"quotes": [quote(NOW-4, bid=1)]}, NOW+1, expected={key})
        self.assertEqual((e.option(key).bid, e.option(key).bid_at), (2, NOW))
        e.market_modes[key] = "live"
        e.apply_quotes({"quotes": [quote(NOW+9)]}, NOW+2, expected={key}, delivery="live")
        self.assertEqual(e.quote_diagnostic(key, NOW+2)["status"], "clock_ahead")
        self.assertIn(key, e.quote_rest_keys(NOW+2))
        e.apply_quotes({"quotes": [quote(NOW+3, bid=3)]}, NOW+3, expected={key}, started=NOW+2)
        self.assertTrue(e.quote_fresh(key, NOW+3))

    def test_price_reversal_label_survives_same_direction_fast_leg(self):
        now = CLOSE-600
        for sign, side, label in ((1, "CALL", "V形反转"), (-1, "PUT", "A形反转")):
            with self.subTest(side=side):
                e = engine()
                e.cfg.nightwatch_market_stream = True
                e.flow_gap = True
                offsets = [5, 4, 2, 0, -2, -4, -2, 0, 1.5, 3]
                for i, offset in enumerate(offsets):
                    at = now-90+i*10
                    self.assertTrue(e.apply_market_index(
                        {"ticker": "SPX", "as_of": iso(at), "index_points": 7400+sign*offset}, at, "live"))
                frame = e.snapshot(now)
                self.assertEqual(frame["playbook"]["direction"], "STAND_BY")
                self.assertEqual(frame["playbook"]["price_preview"]["label"], label)
                self.assertEqual(frame["playbook"]["price_preview"]["tier"], "leg")
                self.assertIsNone(frame.get("multi_leg"))
                self.assertEqual(frame["tail_space"]["leg"]["side"], side)


class ArchiveRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_nonfinite_optional_value_does_not_block_local_archive(self):
        e = engine()
        with TemporaryDirectory() as folder:
            archive = SessionArchive(folder, e.session, e.started_at, e.run_id, "fixture")
            archive.flow(order(avg_fill_usd=float("nan")), NOW)
            archive.record("index", NOW, {"value": 7400})
            await archive.finish(NOW+1, manual=True)
            self.assertTrue(archive.finished)
            with ZipFile(archive.output) as package:
                observed = package.read("observations.jsonl")
            self.assertNotIn(b"NaN", observed)
            flow, index = map(json.loads, observed.splitlines())
            self.assertIsNone(flow["data"]["avg_fill_usd"])
            self.assertEqual(index["data"]["value"], 7400)

    def test_archive_captures_distinct_shape_updates_within_one_second(self):
        e = engine()
        now = CLOSE-600
        with TemporaryDirectory() as folder:
            archive = SessionArchive(folder, e.session, e.started_at, e.run_id, "fixture")
            for time_offset, label in ((0, "M形二冲回落观察"), (.25, "M形颈线跌破确认")):
                frame = e.snapshot(now+time_offset)
                frame["tail_space"]["label"] = label
                archive.frame(frame)
            self.assertEqual(archive.counts["assessment"], 2)
