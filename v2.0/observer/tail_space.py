"""Tail observations, kept apart from the trade feed and its directional score."""
from collections import defaultdict
from datetime import datetime
from .clock import NY


def clock(ts):
    return datetime.fromtimestamp(ts, NY).strftime("%H:%M:%S")


def band(spot, rows, now):
    if not spot or not rows:
        return None
    paired = {(q["strike"],q["right"]):q for q in rows}
    k = min((q["strike"] for q in rows), key=lambda k:(abs(k-spot),k))
    if abs(k-spot)>5:
        return None
    legs = [paired.get((k,r)) for r in "CP"]
    if not all(q and q["fresh"] and 0<=now-q["quoted_at"]<=20 and
               0<q["bid"]<=q["ask"] and q["ask"]-q["bid"]<=max(.30,.20*q["bid"]) for q in legs):
        return None
    a,b = [q["quoted_at"] for q in legs]
    if abs(a-b)>5:
        return None
    points=sum((q["bid"]+q["ask"])/2 for q in legs)
    return dict(strike=k, width=round(points,2), low=round(k-points,2),
                high=round(k+points,2), at=min(a,b))


def waves(path):
    """Alternating extremes: reversal must travel 3 points. Last extreme is provisional."""
    if len(path)<2: return []
    piv=[]; hi=lo=ext=path[0]; side=0
    for row in path[1:]:
        t,p=row
        if not side:
            if p<lo[1]: lo=row
            if p>hi[1]: hi=row
            if hi[1]-lo[1]>=3:
                side=1 if hi[0]>lo[0] else -1
                piv.append(lo if side==1 else hi); ext=hi if side==1 else lo
        elif side*(p-ext[1])>=0: ext=row
        elif side*(ext[1]-p)>=3:
            piv.append(ext); side=-side; ext=row
    return piv+[ext] if side else []


def pattern(path):
    pts=waves(path)
    for i in range(len(pts)-4,-1,-1):
        a,h,l,j=pts[i:i+4]
        sign=1 if h[1]>a[1] else -1
        A,H,L,J=(p[1]*sign for p in (a,h,l,j))
        if (H-A<5 or H-L<3 or L<=A or J-L<3 or J<H-2 or
                min(h[0]-a[0],l[0]-h[0],j[0]-l[0])<10): continue
        # Continue monitoring this second thrust while it is relevant.
        tail=[(t,p*sign) for t,p in path if t>=j[0]]
        if not tail or tail[-1][0]-j[0]>300: continue
        last=tail[-1][1]
        kind='second' if J>=H else 'attempt'
        if last>=H+.5 and J-last>=1: kind='hold'
        if last<H and J-last>=1: kind='reject'
        if last<=L+1 and J-last>=3: kind='retest'
        broken=next((t for t,p in tail if p<L-.5),None)
        if broken is not None and last<L-.5:
            kind='break'
            # A failed retest needs a rebound AFTER a break and fresh rejection.
            for n,(t,p) in enumerate(tail):
                if t>broken and L-1<=p<=L+.5 and min(v for _,v in tail[:n])<L-1 and last<p-.5 and max(v for _,v in tail[n:])<=L+.5:
                    kind='failed';break
        labels={1:['N形二次上冲','二次上冲测试前高','回踩仍守前高','二次上冲遇阻','二冲回落 · 重测中间低点','跌破中间低点 · 等反抽','N形失败 · 疑似转A'],
               -1:['反N形二次下探','二次下探测试前低','反抽仍在前低下方','二次下探遇阻','二探回升 · 重测中间高点','越过中间高点 · 等回踩','反N形失败 · 疑似转V']}
        return dict(label=labels[sign][['second','attempt','hold','reject','retest','break','failed'].index(kind)],
                    first=h[1],middle=l[1],second=j[1],side=sign,kind=kind)
    return None


def current_leg(path):
    """Causal leg observation. Does not wait for a complete letter or vote."""
    if len(path)<3:return None
    # Preserve extremes; this buffer is the actual source path, never projected.
    pts=waves(path)
    if len(pts)<2:return None
    a,b=pts[-2:]
    last=path[-1]
    sign=1 if b[1]>a[1] else -1
    if abs(b[1]-a[1])<3 or b[0]-a[0]<3:return None
    giveback=(b[1]-last[1])*sign
    kind='fading' if giveback>=1 else 'active'
    elapsed=last[0]-b[0]
    if elapsed>20 and kind=='active':kind='stalled'
    label=('上行段' if sign==1 else '下行段')+('回吐观察' if kind=='fading' else '推进放缓' if kind=='stalled' else '正在推进')
    # If a fresh opposite leg has already travelled 3 points, waves has
    # switched to it. This happens before a completed V/A/W/N is knowable.
    return dict(side='CALL' if sign==1 else 'PUT',label=label,kind=kind,
                start=a[1],extreme=b[1],at=last[0],pivot=a[1],move=round(abs(last[1]-a[1]),2),
                note='起点失守则本段观察失效；不是进场指令')


def double_turn(path):
    """W / M stages available as soon as each real pivot exists."""
    pts=waves(path)
    if len(pts)<4:return None
    candidates=[]
    for offset in range(len(pts)-4,max(-1,len(pts)-7),-1):
        a,b,c,d=pts[offset:offset+4]
        sign=1 if a[1]>b[1] else -1
        A,B,C,D=(r[1]*sign for r in (a,b,c,d))
        if A-B<5 or C-B<3 or C-D<3 or abs(D-B)>3:continue
        if min(b[0]-a[0],c[0]-b[0],d[0]-c[0])<3:continue
        now,last=path[-1];value=last*sign
        if now-d[0]>180:continue
        name='W' if sign==1 else 'M'
        label=name+'形二次'+('探底' if sign==1 else '冲顶')+'观察'
        if value>=D+1:label=name+'形'+('二探反弹' if sign==1 else '二冲回落')+'观察'
        tail=[(t,p*sign) for t,p in path if t>d[0]]
        above=[(t,p) for t,p in tail if p>C+.5]
        if value>C:
            label=name+'形颈线'+('突破' if sign==1 else '跌破')+'观察'
            if above and now-above[0][0]>=3 and all(p>C for t,p in tail if t>=above[0][0]):
                label=name+'形颈线'+('突破' if sign==1 else '跌破')+'确认'
        elif above:label=name+'形颈线'+('突破后回吐' if sign==1 else '跌破后回收')
        if value<min(B,D)-.5:label=name+'形观察失效'
        rank=0 if '失效' in label else 4 if '确认' in label else 3 if value>C else 2 if above else 1
        candidates.append((rank,d[0],dict(label=label,first=b[1],middle=c[1],second=d[1],side=sign,kind='double')))
    return max(candidates,key=lambda x:x[:2])[2] if candidates else None


class TailSpace:
    def __init__(self):
        self.paths=defaultdict(list); self.runs={}; self.marks={}; self.excursions={}

    def record(self,src,row,end,now):
        if not row:return
        start=end-1800
        t,p=row
        if t<start or not 0<=now-t<=45:return
        path=self.paths[src]
        if path and t<=path[-1][0]:return
        if path and t-path[-1][0]>45:
            path.clear();self.runs.pop(src,None)
        if t<end-600 and path:
            past=[r for r in path if t-120<=r[0]<=t-15]
            if len(past)>=3 and t-past[0][0]>=55:
                for s in (1,-1):
                    edge=max(v*s for _,v in past)
                    if p*s>=edge+1 and p*s-min(v*s for _,v in past)>=4:
                        old=self.runs.get(src)
                        if not old or old['side']!=s or min(v*s for tt,v in path if tt>=old['at'])<old['level']*s-1:
                            self.runs[src]=dict(at=t,level=edge*s,side=s)
        path.append((t,p))

    def observe(self, frame, end, now, samples):
        active=bool(end and frame["market_open"] and 0<end-now<=1800)
        marks=[(clock(end-d)[:5],end-d) for d in (600,480,300,180)] if end else []
        result=dict(active=active, marks={k:dict(v) for k,v in self.marks.items()}, times=[k for k,_ in marks])
        if not active: return result
        start=end-1800
        for src,row in samples.items():self.record(src,row,end,now)
        name=next((s for s in ('market','massive','gex','parity') if samples.get(s) and self.paths[s] and self.paths[s][-1]==samples[s] and 0<=now-samples[s][0]<=45),None)
        phase=sum(now>=boundary for _,boundary in marks)
        result.update(phase=phase,name=name)
        current=None; label='等待有效价格'; shape=None; run=None; leg=None
        if name:
            path=self.paths[name];t,p=path[-1];shape=double_turn(path) or pattern(path);run=self.runs.get(name)
            current=band(p,frame['api']['quotes'],now)
            leg=current_leg(path)
            pin=frame['playbook']['pin']['state']=='ACTIVE'
            if pin: label='疑似 pin 盘'
            elif shape: label=shape['label']
            elif run:
                still=(p-run['level'])*run['side']>=0
                label=(('疑似提前上冲' if run['side']==1 else '疑似提前下探') if phase==0 and still else
                       ('上冲仍守突破位' if run['side']==1 else '下探仍压在破位下方') if still else '抢跑已回吐 · 未确认反转')
            else: label=(frame['playbook'].get('regime') or {}).get('label') or (frame['playbook'].get('price_preview') or {}).get('label') or '未见明确抢跑或二次冲击'
            for k,boundary in marks:
                if boundary<=now<boundary+60 and t>=boundary:
                    m=self.marks.setdefault(k,{})
                    if 'label' not in m: m.update(label=label,at=t,spot=p,source=name)
                    if current and current['at']>=boundary and 'band' not in m: m['band']=current.copy()
            notes=[]
            for k,m in self.marks.items():
                b=m.get('band')
                if not b or t<=b['at']: continue
                key=(k,name);side='上沿' if p>b['high'] else '下沿' if p<b['low'] else ''
                if side: self.excursions[key]=side
                if key in self.excursions:
                    notes.append((k+' '+('越过上沿' if side=='上沿' else '跌破下沿' if side else '已从'+self.excursions[key]+'回到区间内')))
            result['comparison']='；'.join(notes)
        if marks and self.marks.get(marks[0][0],{}).get('spot') is not None and any(k in self.marks for k,_ in marks[1:]):
            k0=marks[0][0]; k1=next(k for k,_ in reversed(marks[1:]) if k in self.marks)
            a,b=self.marks[k0],self.marks[k1]
            delta=(f" · {b['spot']-a['spot']:+.2f} 点" if a['source']==b['source'] else " · 价格源切换")
            result['review']=f"{k1} 对照 {k0}：{a['label']} → {b['label']}{delta}"

        result.update(label=label,shape=shape,run=run,leg=leg,current=current,marks={k:dict(v) for k,v in self.marks.items()})
        return result


def preliminary_leg(path, now):
    """Price-only observation of an already moving leg, not a future reversal."""
    recent=[(t,p) for t,p in path if now-45<=t<=now]
    if len(recent)<3 or now-recent[-1][0]>10:
        return None
    # A single source jump followed by a flat quote is not directional evidence.
    start=0
    for i in range(1,len(recent)):
        if recent[i][0]-recent[i-1][0]>10:start=i
    recent=recent[start:]
    if len(recent)<3:return None
    leg=current_leg(recent)
    if not leg or leg['kind']!='active':return None
    last=recent[-1]
    sign=1 if leg['side']=='CALL' else -1
    # Need two actual advances in the current leg and recent progress.
    points=[(t,p) for t,p in recent if t<=last[0]]
    pivot=max((i for i,(_,p) in enumerate(points) if p==leg['start']),default=-1)
    advances=[b[0] for a,b in zip(points[pivot:],points[pivot+1:]) if (b[1]-a[1])*sign>=.1]
    if pivot<0 or len(advances)<2 or now-advances[-1]>10:return None
    return leg
