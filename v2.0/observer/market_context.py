"""Small read-only context from observed stock trades and priceable option legs."""
from collections import defaultdict
from statistics import median

from .market_stream import STOCKS


class StockTape:
    def __init__(self):
        self.start={}
        self.prices=defaultdict(dict)
        self.volumes=defaultdict(dict)

    def subscribe(self,ticker,now):
        if ticker in STOCKS and ticker not in self.start:
            self.start[ticker]=now
            self.prices[ticker].clear();self.volumes[ticker].clear()

    def unsubscribe(self,ticker):
        self.start.pop(ticker,None)
        self.prices.pop(ticker,None);self.volumes.pop(ticker,None)

    def record(self,ticker,ts,price,size,now):
        if ticker not in self.start or ts<self.start[ticker] or not now-300<=ts<=now+2:
            return
        # Same millisecond, same size and price may be distinct prints. Count
        # all sizes; only price storage is reduced to the last event per second.
        sec,minute=int(ts),int(ts//60)
        p,v=self.prices[ticker],self.volumes[ticker]
        if sec not in p or ts>=p[sec][0]: p[sec]=(ts,price)
        v[minute]=v.get(minute,0)+size
        # Cheap periodic trim rather than a scan per high-frequency print.
        if len(p)>180:
            for k in [k for k in p if k<now-120]:del p[k]
        if len(v)>7:
            for k in [k for k in v if k<int(now//60)-5]:del v[k]

    def snapshot(self,now):
        rows=[]
        end=int(now//60)
        for ticker in STOCKS:
            p=self.prices.get(ticker,{})
            values=sorted((t,v) for t,v in p.values() if now-60<=t<=now)
            fresh=bool(values and now-values[-1][0]<=15)
            change=None
            if fresh and values[-1][0]-values[0][0]>=45:
                change=round(100*(values[-1][1]/values[0][1]-1),3)
            ratio=None
            v=self.volumes.get(ticker,{})
            if fresh and self.start.get(ticker,now)<=60*(end-4):
                base=[v.get(m,0) for m in range(end-4,end-1)]
                if min(base)>0 and v.get(end-1,0)>0:
                    ratio=round(v[end-1]/median(base),2)
            rows.append(dict(ticker=ticker,change_pct=change,volume_ratio=ratio,
                             price=values[-1][1] if fresh else None,at=values[-1][0] if fresh else None))
        return dict(rows=rows)


def multi_leg(spot, direction, pin, band, quote, greeks, strikes, now):
    """Use synchronized actual bid/ask for debit; Greeks annotate, never vote."""
    if not spot or not strikes or direction not in ('CALL','PUT') and pin is None:
        return None
    right='P' if direction=='PUT' and pin is None else 'C'
    center=min(strikes,key=lambda k:(abs(k-(pin if pin is not None else spot)),k))
    if abs(center-(pin if pin is not None else spot))>5:return None
    if pin is not None:
        target=max(abs(band['low']-center),abs(band['high']-center)) if band else 10
    else:
        target=max(0,band['high']-center if right=='C' else center-band['low']) if band else 10
    for width in sorted((5,10,15),key=lambda w:(abs(w-target),w)):
        if pin is not None:
            keys=[((center-width,right),1),((center,right),-2),((center+width,right),1)]
        else:
            keys=[((center,right),1),((center+(width if right=='C' else -width),right),-1)]
        if not all(k[0] in strikes for k,_ in keys):continue
        rows=[(quote(k),n,k) for k,n in keys]
        if not all(r and r['fresh'] and 0<=now-r['quoted_at']<=20 and 0<r['bid']<=r['ask'] for r,_,_ in rows):continue
        times=[r['quoted_at'] for r,_,_ in rows]
        if max(times)-min(times)>5:continue
        debit=round(sum(n*(r['ask'] if n>0 else r['bid']) for r,n,_ in rows),2)
        if not 0<debit<width:continue
        gs=[(greeks(k),n) for _,n,k in rows]
        delta=round(sum(g['delta']*n for g,n in gs),3) if all(g and g.get('delta') is not None for g,n in gs) else None
        return dict(kind='BUTTERFLY' if pin is not None else 'VERTICAL',right=right,width=width,
                    legs=[dict(strike=k[0],quantity=n) for k,n in keys],debit=debit,max_loss=round(debit*100,2),
                    max_profit=round((width-debit)*100,2),at=min(times),delta=delta,
                    greek_at=min(g['at'] for g,_ in gs) if delta is not None else None)
    return None
