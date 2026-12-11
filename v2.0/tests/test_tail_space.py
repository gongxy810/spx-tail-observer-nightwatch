import unittest
from datetime import datetime
from observer.clock import NY
from observer.tail_space import TailSpace, band, pattern
from observer.config import Config
from observer.nightwatch import NightwatchEngine, symbol


class TailSpaceTests(unittest.TestCase):
    def test_second_push_retest_and_failed_retest_are_distinct(self):
        vals=[7152,7156,7165,7180,7191,7187,7182,7186,7195,7199.2,7195,7190,7183,7179,7181.5,7178]
        for sign in (1,-1):
            path=[(i*15,7200+sign*(v-7200)) for i,v in enumerate(vals)]
            self.assertIsNone(pattern(path[:8]))
            for n,k in ((10,'second'),(11,'hold'),(12,'reject'),(13,'retest'),(14,'break'),(16,'failed')):
                x=pattern(path[:n]);self.assertEqual((x['side'],x['kind']),(sign,k))
                self.assertAlmostEqual(x['middle'],7200+sign*(7182-7200))
    def test_no_waves_from_flat_or_one_spike(self):
        for ps in ([7000,7000.5,6999.5]*9,[7000]*60+[7030,7000]):
            self.assertIsNone(pattern(list(enumerate(ps))))
    def test_window_and_independent_freezes(self):
        for hr,day in ((16,25),(13,27)):
            end=datetime(2026,11,day,hr,0,tzinfo=NY).timestamp()
            s=TailSpace()
            def frame(rem,mid,spot,lag=0):
                t=end-rem
                quotes=[dict(strike=round(spot/5)*5,right=r,bid=mid-.1,ask=mid+.1,
                             fresh=True,quoted_at=t-lag) for r in 'CP']
                return s.observe({'market_open':True,'api':{'quotes':quotes},'playbook':{'pin':{'state':'WAIT'}}},end,t,{'gex':(t,spot)})
            for rem,px in ((990,7176),(975,7176),(960,7177),(945,7178),(930,7180),(915,7183)):
                x=frame(rem,4,px)
            self.assertTrue(x['run']);self.assertLess(x['run']['at'],end-900)
            keys=x['times']; self.assertTrue(keys[1].endswith(':52')); self.assertTrue(keys[2].endswith(':55'))
            x=frame(600,6,7180,2); self.assertNotIn('band',x['marks'][keys[0]])
            x=frame(596,6,7180); self.assertEqual(x['marks'][keys[0]]['band']['high'],7192)
            x=frame(480,5,7185);self.assertIn(keys[1],x['marks'])
            x=frame(301,4,7195);self.assertIn('越过上沿',x['comparison'])
            x=frame(300,3,7195);self.assertEqual(x['phase'],3)
            x=frame(260,2,7184);self.assertIn('回到区间内',x['comparison'])
            self.assertEqual([x['marks'][k]['band']['width'] for k in keys[:3]],[12,10,6])
            self.assertEqual(x['current']['width'],4)
            self.assertIsNone(frame(250,2,7184,45)['current'])
            x=frame(0,2,7184);self.assertFalse(x['active']);self.assertEqual(len(x['marks']),3)
    def test_late_start_does_not_backdate(self):
        s=TailSpace();end=1700000000;now=end-110
        x=s.observe({'market_open':True,'api':{'quotes':[]},'playbook':{'pin':{'state':'WAIT'}}},end,now,{'gex':(now,7150)})
        self.assertEqual(x['marks'],{})
    def test_nightwatch_actual_quote_pipeline_on_early_close(self):
        ts=datetime(2026,11,27,12,55,4,tzinfo=NY).timestamp()
        dt=datetime.fromtimestamp(ts,NY)
        e=NightwatchEngine(Config(source="nightwatch",nightwatch_key="fixture"))
        e.roll_day(ts);e.apply_gex(dict(session_date_et=e.day,snapshot_at=dt.isoformat(),spot_usd=7180,state='fresh',summary={},strikes=[]),{'data_freshness_seconds':0},ts)
        def sym(r):return symbol((7180,r),e.day)
        e.apply_chain([{'contract_symbol':sym(r)} for r in 'CP'],ts)
        e.apply_quotes({'quotes':[dict(contract_symbol=sym(r),quoted_at=dt.isoformat(),bid_usd=m-.1,ask_usd=m+.1) for r,m in [('C',6.2),('P',5.8)]]},ts)
        f=e.snapshot(ts);z=f['tail_space'];self.assertEqual((z['phase'],z['current']['low'],z['current']['high']),(3,7168,7192))
        self.assertIn('12:55',z['marks']);self.assertNotIn('12:50',z['marks'])
        self.assertEqual(f['playbook']['direction'],'STAND_BY')
        e.roll_day(ts+86400);self.assertFalse(e.tail_space.marks)
