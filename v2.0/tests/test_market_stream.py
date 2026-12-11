import asyncio
from datetime import datetime
import json
import unittest
from unittest.mock import AsyncMock, patch
import httpx

from observer.nightwatch import Client, Service, ProviderError, symbol, NightwatchEngine
from observer.market_stream import MARKET_URL, receive_market
from observer.market_context import StockTape, multi_leg
from observer.config import Config
from observer.clock import NY
from observer.tail_space import current_leg, double_turn, TailSpace
from test_nightwatch import engine, NOW, DAY, iso


class MarketTests(unittest.TestCase):
    def setup(self):
        e=engine();e.cfg.nightwatch_market_stream=True
        e.apply_chain([{'contract_symbol':symbol((k,r),DAY)} for k in range(7380,7425,5) for r in 'CP'],NOW)
        s=Service(e.cfg,e,None);s.day=DAY;s.ready=True
        s.market_event(DAY,{'type':'hello'},NOW)
        s.market_event(DAY,{'type':'subscribed','channel':'index-price','tickers':['SPX']},NOW)
        return e,s
    def test_actual_index_not_overwritten_by_gex_or_older_snapshot(self):
        e,s=self.setup()
        row=dict(ticker='SPX',as_of=iso(NOW+1),index_points=7407.5)
        s.market_event(DAY,dict(type='data',channel='index-price',rows=[row]),NOW+1)
        self.assertEqual(e.spot,7407.5);self.assertEqual(e.spot_origin,'market')
        old=dict(e.native,snapshot_at=iso(NOW+2),spot_usd=7400)
        e.apply_gex(old,{'data_freshness_seconds':0},NOW+2)
        self.assertEqual(e.spot,7407.5)
        self.assertFalse(e.apply_market_index(dict(row,as_of=iso(NOW),index_points=7390),NOW+2,'rest'))
        self.assertTrue(e.snapshot(NOW+2)['spot_label'].endswith('实时指数'))
        s.market_lost('fixture')
        self.assertEqual(e.flow_transport,'rest') # independent socket does not alter flow mode
        e.flow_transport='stream';s.market_lost('again');self.assertEqual(e.flow_transport,'stream')
        e.apply_gex(dict(old,snapshot_at=iso(NOW+47)),{'data_freshness_seconds':0},NOW+47)
        self.assertEqual(e.spot_origin,'gex');self.assertEqual(e.spot_history[0][1],7400)

    def test_slightly_ahead_index_ticks_are_used_at_source_time(self):
        e, service = self.setup()
        now = datetime.fromisoformat(DAY+'T15:50:00').replace(tzinfo=NY).timestamp()
        rows = [dict(ticker='SPX', as_of=iso(now+offset), index_points=price)
                for offset, price in ((.5, 7402), (.75, 7404), (8, 7499))]
        service.market_event(DAY, dict(type='data', channel='index-price', rows=rows), now)
        self.assertEqual(e.snapshot(now+.25)['spot_label'], 'SPX · GEX 上下文价')
        self.assertEqual(e.snapshot(now+.5)['spot'], 7402)
        frame = e.snapshot(now+.75)
        self.assertEqual((frame['spot'], frame['spot_at']), (7404, now+.75))
        self.assertEqual(frame['candidate_spot']['source'], 'market')
        self.assertEqual(e.snapshot(now+8)['spot'], 7404)
    def test_partial_quotes_mode_retraction_and_rest_race(self):
        e,s=self.setup();keys=sorted(e.focus)
        def row(k,t=NOW,bid=2):return dict(contract_symbol=symbol(k,DAY),quoted_at=iso(t),bid_usd=bid,ask_usd=2.1)
        e.apply_quotes({'quotes':[row(k) for k in keys]},NOW)
        k=keys[0];other=keys[1]
        s.market_event(DAY,dict(type='subscribed',channel='option-quotes',contracts=[symbol(k,DAY)],mode='live'),NOW)
        s.market_event(DAY,dict(type='data',channel='option-quotes',rows=[row(k,NOW+1)],mode='live'),NOW+1)
        self.assertTrue(e.quote_fresh(other,NOW+1))
        e.apply_quotes({'quotes':[]},NOW+2,expected={k},started=NOW+.5)
        self.assertTrue(e.quote_fresh(k,NOW+2))
        s.market_event(DAY,dict(type='data',channel='option-quotes',rows=[row(k,NOW+3,None)],mode='live'),NOW+3)
        self.assertFalse(e.quote_fresh(k,NOW+3));self.assertTrue(e.quote_fresh(other,NOW+3))
        e.apply_quotes({'quotes':[row(k,NOW+2)]},NOW+4,expected={k},started=NOW+2)
        self.assertFalse(e.quote_fresh(k,NOW+4))
        self.assertNotIn(k,e.quote_rest_keys(NOW+4)) # explicit invalid quote is a source observation
        self.assertIn(k,e.quote_rest_keys(NOW+24))
        s.market_event(DAY,dict(type='subscribed',channel='option-quotes',contracts=[symbol(k,DAY)],mode='snapshot'),NOW+5)
        s.market_event(DAY,dict(type='data',channel='option-quotes',rows=[row(k,NOW+6)],mode='snapshot'),NOW+6)
        self.assertEqual(e.quote_results[k]['delivery'],'snapshot')
    def test_greeks_source_times_decimal_iv_and_no_gex_replacement(self):
        e,s=self.setup();k=next(iter(e.focus))
        row=dict(contract_symbol=symbol(k,DAY),quoted_at=iso(NOW),underlying_at=iso(NOW),delta=.4 if k[1]=='C' else -.4,gamma=.01,implied_vol=.2)
        e.apply_market_greeks({'contracts':[row]},NOW)
        self.assertEqual(e.recent_greeks(k,NOW)['iv'],.2)
        self.assertIsNone(e.recent_greeks(k,NOW+91))
        e.apply_market_greeks({'contracts':[dict(row,delta=.9,underlying_at=iso(NOW-100))]},NOW)
        self.assertEqual(e.recent_greeks(k,NOW)['delta'],row['delta'])
        self.assertTrue(e.model_modules(NOW)[0]['native'])
    def test_current_leg_before_completed_letter_and_two_directions(self):
        for sign in (1,-1):
            path=[(i*2,7000+sign*v) for i,v in enumerate([0,-4,-6,-4,-2,0])]
            leg=current_leg(path)
            self.assertEqual(leg['side'],'CALL' if sign==1 else 'PUT')
            self.assertEqual(leg['kind'],'active')
            self.assertEqual(current_leg(path+[(13,7000-sign*1.5)])['kind'],'fading')
    def test_w_m_second_test_and_neckline_dont_require_final_shape(self):
        for sign in (1,-1):
            path=[(i*5,7000+sign*v) for i,v in enumerate([0,-6,-10,-6,-3,-7,-10,-8.5])]
            shape=double_turn(path)
            self.assertEqual(shape['label'][0],'W' if sign==1 else 'M')
            self.assertIn('观察',shape['label'])

    def test_w_m_second_pivot_can_briefly_sweep_first(self):
        for sign, shape, second in ((1, 'W', '探底'), (-1, 'M', '冲顶')):
            path = [(i*5, 7400+sign*v) for i,v in enumerate((10, 0, 6, -1, 1, 10, 9.7, -5))]
            self.assertEqual(double_turn(path[:4])['label'], f'{shape}形二次{second}观察')
            self.assertTrue(double_turn(path[:7])['label'].endswith('确认'))
            self.assertEqual(double_turn(path)['label'], f'{shape}形观察失效')
    def test_stock_duplicates_count_unknown_side_and_reset(self):
        t=StockTape();t.subscribe('SPY',NOW)
        t.record('SPY',NOW+1,600,100,NOW+1);t.record('SPY',NOW+1,600,100,NOW+1)
        self.assertEqual(sum(t.volumes['SPY'].values()),200)
        self.assertIsNone(t.snapshot(NOW+1)['rows'][0]['change_pct'])
        t.record('SPY',NOW+61,601,100,NOW+61)
        t.record('SPY',NOW+2,599,100,NOW+61) # delayed print cannot overwrite newer second
        self.assertEqual(t.snapshot(NOW+61)['rows'][0]['price'],601)
        t.unsubscribe('SPY');t.subscribe('SPY',NOW+62)
        self.assertFalse(t.volumes['SPY'])
    def test_debit_multileg_both_sides_and_pin(self):
        def q(k):
            v=10-(k[0]-7400)*(1 if k[1]=='C' else -1)*.5
            return dict(fresh=True,bid=v-.1,ask=v+.1,quoted_at=NOW)
        def g(k):return dict(delta=.5,at=NOW)
        for direction in ('CALL','PUT'):
            x=multi_leg(7400,direction,None,None,q,g,list(range(7380,7425,5)),NOW)
            self.assertEqual(x['kind'],'VERTICAL');self.assertGreater(x['max_loss'],0)
            self.assertLess(x['debit'],x['width'])
        self.assertIsNone(multi_leg(7400,'CALL',None,None,lambda k:None,g,[7400,7410],NOW))


class MarketAsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_market_token_checks_new_url_not_flow_url(self):
        c=Client('fixture',transport=httpx.MockTransport(lambda r:httpx.Response(200,json={'data':{'url':MARKET_URL,'token':'short.fixture'}})))
        self.addAsyncCleanup(c.close)
        self.assertEqual(await c.market_token(),'short.fixture');self.assertEqual(c.units,0)
    async def test_stream_request_and_sparse_rows_and_mode_change(self):
        from websockets.exceptions import ConnectionClosedError
        from websockets.frames import Close
        wanted={'SPXW261117C07400000'};sent=[];events=[]
        frames=iter([{'type':'hello'},{'type':'ping'},
            {'type':'subscribed','channel':'index-price','tickers':['SPX']},
            {'type':'subscribed','channel':'option-quotes','contracts':list(wanted),'mode':'snapshot'},
            {'type':'data','channel':'index-price','rows':[{'ticker':'SPX','index_points':7400}]},
            {'type':'subscribe_rejected','channel':'stock-trades','reason':'restricted'},
            {'type':'subscribed','channel':'option-quotes','contracts':list(wanted),'mode':'live'}])
        class Wire:
            subprotocol='dataplus-v1'
            async def __aenter__(self):return self
            async def __aexit__(self,*a):pass
            async def send(self,x):sent.append(json.loads(x))
            async def recv(self):
                try:return json.dumps(next(frames))
                except StopIteration:raise ConnectionClosedError(Close(4409,''),Close(4409,''),True)
        def dial(url,**kw):
            self.assertEqual(url,MARKET_URL);self.assertEqual(kw['compression'],'deflate');return Wire()
        with self.assertRaisesRegex(Exception,'同账户已有行情连接'):
            await receive_market('fixture',lambda:wanted,events.append,connect=dial)
        self.assertIn({'type':'pong'},sent)
        self.assertEqual({m['channel'] for m in sent if m['type']=='subscribe'},{'index-price','stock-trades','option-quotes'})
        self.assertEqual(events[-1]['mode'],'live')
    async def test_denied_market_does_not_stop_flow(self):
        e=engine();c=AsyncMock();c.market_token.side_effect=ProviderError('SCOPE_INSUFFICIENT',status=403)
        s=Service(e.cfg,e,c);s.ready=True;s.day=DAY;e.flow_transport='stream'
        with patch('observer.nightwatch.time.time',return_value=NOW):await s.market_worker()
        self.assertFalse(s.blocked);self.assertEqual(e.flow_transport,'stream')

class ExtraMarketTests(unittest.TestCase):
    def test_full_live_quotes_do_not_poll_rest_and_follow_new_spot(self):
        e=engine();e.cfg.nightwatch_market_stream=True;e.market_connected=True
        e.apply_chain([{'contract_symbol':symbol((k,r),DAY)} for k in range(7370,7440,5) for r in 'CP'],NOW)
        for k in e.focus:
            e.market_modes[k]='live'
        e.apply_quotes({'quotes':[dict(contract_symbol=symbol(k,DAY),quoted_at=iso(NOW),bid_usd=2,ask_usd=2.1) for k in e.focus]},NOW,expected=e.focus,delivery='live')
        self.assertEqual(e.quote_rest_keys(NOW+10),set())
        e.apply_market_index(dict(ticker='SPX',as_of=iso(NOW+10),index_points=7420),NOW+10,'live')
        self.assertIn((7420,'C'),e.focus)
        self.assertTrue(e.quote_rest_keys(NOW+10))
    def test_t52_snapshot_does_not_replace_t50(self):
        end=datetime(2026,11,25,16,tzinfo=NY).timestamp();s=TailSpace()
        def obs(t,p):return s.observe({'market_open':True,'api':{'quotes':[]},'playbook':{'pin':{'state':'WAIT'}}},end,t,{'market':(t,p)})
        obs(end-600,7000);x=obs(end-480,7004);obs(end-300,6998)
        self.assertEqual(x['times'],['15:50','15:52','15:55','15:57'])
        self.assertEqual(s.marks['15:50']['spot'],7000)
        self.assertEqual(s.marks['15:52']['spot'],7004)
    def test_w_advances_before_and_after_neckline_without_waiting_close(self):
        path=[(i*5,7000+v) for i,v in enumerate([0,-6,-10,-6,-3,-7,-10,-8.5])]
        self.assertIn('反弹观察',double_turn(path)['label'])
        path += [(40,6998),(44,6999)]
        self.assertIn('突破确认',double_turn(path)['label'])
        self.assertIn('回吐',double_turn(path+[(46,6996)])['label'])
