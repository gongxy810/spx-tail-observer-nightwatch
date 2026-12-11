import asyncio
import json
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from zipfile import ZipFile

from observer.clock import NY, Calendar
from observer.market_context import StockTape
from observer.market_stream import STOCKS
from observer.config import Config
from observer.nightwatch import Service, NightwatchEngine, FLOW_LOOKBACK, FLOW_BRIDGE_LIMIT, symbol
from observer.session_archive import SessionArchive, CLOSE_GRACE
from observer.tail_space import preliminary_leg
from test_nightwatch import engine, order, iso, NOW, DAY


def et(hr,minute,sec=0,day=17):
    return datetime(2026,11,day,hr,minute,sec,tzinfo=NY).timestamp()


class Release21Tests(unittest.IsolatedAsyncioTestCase):
    async def test_flow_bridge_bounded_with_real_continuity_not_fake_completion(self):
        e=engine();s=Service(e.cfg,e,AsyncMock());s.ready=True;s.day=DAY
        s.stream_event(DAY,"subscribed",(),NOW)
        s.bridge_pages=FLOW_BRIDGE_LIMIT
        s.due.update(gex=NOW+999,chain=NOW+999,quotes=NOW+999)
        with patch("observer.nightwatch.time.time",return_value=NOW+1):
            await s.step(NOW+1)
        self.assertTrue(e.flow_bridge_wait);self.assertTrue(e.flow_gap)
        self.assertEqual(e.flow_pending_pages,0)
        s.client.get.assert_not_awaited()
        for offset in range(25,FLOW_LOOKBACK+1,25):
            s.stream_event(DAY,"heartbeat",(),NOW+offset)
        self.assertTrue(s.stream_covers(NOW+FLOW_LOOKBACK))
        self.assertFalse(e.flow_gap);self.assertFalse(e.flow_bridge_wait)
        s.stream_lost("fixture")
        self.assertTrue(e.flow_gap)
        self.assertGreaterEqual(s.flow_mark,NOW+FLOW_LOOKBACK-60)
        self.assertFalse(e.flow_bridge_wait)

    async def test_urgent_gex_gets_priority_without_reaging_an_old_frame(self):
        e=engine();t=et(15,57);e.apply_gex(dict(e.native,snapshot_at=iso(t-1)),{"data_freshness_seconds":36},t)
        c=AsyncMock();s=Service(e.cfg,e,c);s.ready=True;s.day=DAY
        s.run_job=AsyncMock()
        s.due.update(gex=t+9,chain=t+90,quotes=t+90,flow=t+90);e.gex_checked_at=t-5
        with patch("observer.nightwatch.time.time",return_value=t):
            await s.step(t)
        s.run_job.assert_awaited_once_with("gex",t)
        self.assertFalse(e.snapshot(t+10)["gex"]["available"])

    def test_only_spy_qqq_and_no_flat_jump_early_leg(self):
        self.assertEqual(STOCKS,("SPY","QQQ"))
        tape=StockTape();tape.subscribe("NVDA",NOW)
        self.assertEqual([r["ticker"] for r in tape.snapshot(NOW)["rows"]],list(STOCKS))
        for vals in ([7000,7000,7005,7005],[7000,7001,7002,7002]):
            self.assertIsNone(preliminary_leg(list(zip(range(0,16,4),vals)),12))
        for side in (1,-1):
            leg=preliminary_leg([(i*2,7000+side*v) for i,v in enumerate((0,1,2,4))],6)
            self.assertEqual(leg["side"],"CALL" if side==1 else "PUT")

    def test_last_minute_initial_direction_even_with_stale_gex_and_flow_gap(self):
        e=engine();e.cfg.nightwatch_market_stream=True;e.cfg.nightwatch_flow_stream=True;t=et(15,59,40)
        e.apply_chain([{"contract_symbol":symbol((k,r),DAY)} for k in range(7390,7420,5) for r in "CP"],t)
        e.connected=True;e.flow_gap=True;e.last_flow_ok=t+6
        for i,v in enumerate([7400.,7401.,7402.,7404.]):
            a=t+i*2
            e.apply_market_index(dict(ticker="SPX",as_of=iso(a),index_points=v),a,"live")
        e.apply_flow([order("near",when=t+5),order("far",when=t+5,contract_symbol=symbol((7430,"C"),DAY))],t+6,include_backfill=True)
        f=e.snapshot(t+6)
        self.assertEqual(f["playbook"]["direction"],"STAND_BY")
        self.assertEqual(f["playbook"]["price_preview"]["tier"],"leg")
        self.assertEqual(f["playbook"]["price_preview"]["side"],"CALL")
        self.assertEqual(f["tail_candidate"]["strike"],7405)
        self.assertIn("GEX 未确认",f["playbook"]["price_preview"]["unconfirmed"])
        e.tail_journal.observe(f)
        self.assertEqual(e.tail_journal.changes[-1]["stage"],"PRICE")
        self.assertIsNone(e.snapshot(t+30)["tail_candidate"])
        self.assertIsNone(e.snapshot(et(16,0))["tail_candidate"])

    async def test_archive_skips_repeated_quote_rows_but_saves_state_and_price_changes(self):
        with TemporaryDirectory() as d:
            e = engine()
            e.started_at = NOW
            archive = SessionArchive(d, e.session, NOW, e.run_id, 'fixture')
            e.archive = archive
            key = (7400, 'P')
            quote = dict(contract_symbol=symbol(key, DAY), quoted_at=iso(NOW+2.6), bid_usd=2, ask_usd=2.1)
            for offset, ask in ((0, 2.1), (.1, 2.1), (.7, 2.1), (.8, 2.1), (.9, 2.2), (1, 2.2)):
                e.apply_quotes({'quotes': [dict(quote, ask_usd=ask)]}, NOW+offset, expected={key}, delivery='live')
            await archive.finish(NOW+5, manual=True)
            with ZipFile(archive.output) as z:
                rows = [json.loads(line)['data'] for line in z.read('observations.jsonl').splitlines()]
            self.assertEqual([(q['at'], q['status'], q['ask']) for q in rows],
                             [(NOW+2.6, 'clock_ahead', 2.1), (NOW+2.6, 'ok', 2.1), (NOW+2.6, 'ok', 2.2)])

    async def test_archive_before_tail_to_grace_and_drive_copy(self):
        for day,hr in [(17,16),(27,13)]:
            with TemporaryDirectory() as d:
                root=Path(d)/"local";cloud=Path(d)/"drive";cloud.mkdir()
                root.mkdir();(root/"sync-folder.txt").write_text(str(cloud))
                e=NightwatchEngine(Config(source="nightwatch",nightwatch_key="not-in-archive",nightwatch_market_stream=True))
                start=et(hr-2,20,day=day);end=et(hr,0,day=day)
                if hr==13:start=et(11,20,day=day)
                e.started_at=start;e.roll_day(start);e.connected=True
                ar=SessionArchive(root,e.session,start,e.run_id,"0.2.21");e.archive=ar
                for t,p in [(start,7000),(end-1800,7001),(end-180,7002),(end-2,7004)]:
                    e.apply_market_index(dict(ticker="SPX",as_of=iso(t),index_points=p),t,"live")
                    f=e.snapshot(t);ar.frame(f)
                self.assertFalse(ar.finished)
                await ar.tick(end+1)
                self.assertIn("晚到",ar.state)
                row=order("late",when=end-1,session_date=e.day,contract_symbol=symbol((7005,"C"),e.day))
                s=Service(e.cfg,e,None);s.day=e.day;s.stream_since=end-10
                s.stream_event(e.day,"flow",[row,dict(row,aggregate_id="post",occurred_at=iso(end+1))],end+10)
                await ar.tick(end+CLOSE_GRACE)
                self.assertTrue(ar.finished)
                self.assertEqual(ar.output.read_bytes(),(cloud/e.day/ar.output.name).read_bytes())
                with ZipFile(ar.output) as z:
                    m=json.loads(z.read("session.json"));rows=[json.loads(line) for line in z.read("observations.jsonl").splitlines()]
                    self.assertEqual(m["collection_start"],start)
                    self.assertEqual(m["tail_start"],end-1800)
                    self.assertFalse(m["ended_early"]);self.assertTrue(m["grace_completed"])
                    self.assertTrue(any(x["type"]=="index" and not x["tail"] for x in rows))
                    self.assertEqual([x["data"]["aggregate_id"] for x in rows if x["type"]=="flow"],["late"])
                    self.assertNotIn(b"not-in-archive",z.read("observations.jsonl"))
                self.assertIn("已交给",ar.sync_state)
