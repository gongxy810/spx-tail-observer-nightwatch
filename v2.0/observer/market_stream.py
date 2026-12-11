"""Independent Nightwatch market-data socket; no Flow reconciliation here."""
import asyncio
import json
import logging

from .flow_stream import PROTOCOL, IDLE_LIMIT, StreamError

MARKET_URL = "wss://stream.yehangshe.com/v1/stream"
STOCKS = ("SPY", "QQQ")


async def receive_market(token, desired_quotes, on_event, *, connect=None, clock=None):
    """Subscribe only to wanted contracts. Reconcile removals before additions.

    ACKs and incoming rows are independent per instrument. One denied channel
    does not take down Flow, or even the other channels on this socket.
    """
    try:
        from websockets.asyncio.client import connect as websocket_connect
        from websockets.exceptions import ConnectionClosed, InvalidHandshake, InvalidStatus
    except ImportError:
        raise StreamError("行情推送依赖未安装", stop=True) from None

    class OfficialConnection(websocket_connect):
        def process_redirect(self, exc):
            return exc

    wire_log = logging.getLogger(__name__ + ".wire")
    wire_log.setLevel(logging.WARNING)
    dial = connect or OfficialConnection
    clock = clock or asyncio.get_running_loop().time
    sent, rejected, unsub_pending = set(), {}, {}
    quote_restricted = False
    retry_at = {}
    fixed = {"index-price": {"SPX"}, "stock-trades": set(STOCKS)}
    fixed_pending = {k:set(v) for k,v in fixed.items()}
    sequence = 0
    try:
        async with dial(MARKET_URL, subprotocols=[PROTOCOL, token], compression="deflate",
                        ping_interval=None, open_timeout=10, close_timeout=2, logger=wire_log) as ws:
            if ws.subprotocol != PROTOCOL:
                raise StreamError("行情握手协议不匹配", stop=True)

            async def send(kind, channel, field, values):
                nonlocal sequence
                if values:
                    sequence += 1
                    await ws.send(json.dumps({"type":kind,"id":f"m{sequence}","channel":channel,field:sorted(values)}))

            async def receive(timeout):
                raw = await asyncio.wait_for(ws.recv(), timeout)
                msg = json.loads(raw) if isinstance(raw, str) else None
                if not isinstance(msg, dict):
                    raise StreamError("行情推送消息无效")
                return msg

            if (await receive(10)).get("type") != "hello":
                raise StreamError("未收到行情握手确认")
            on_event({"type":"hello"})
            for name,tickers in fixed.items():
                await send("subscribe",name,"tickers",tickers)
            last_message = clock()
            next_sync = 0
            while True:
                now = clock()
                if now >= next_sync:
                    next_sync = now+1
                    wanted = set(desired_quotes())
                    if len(wanted)>200:
                        raise StreamError("重点报价订阅超过上限",stop=True)
                    # ACK the removals before adding replacements. This also
                    # prevents old-subscription packets entering the new set.
                    if unsub_pending and now >= min(unsub_pending.values()):
                        raise StreamError("行情报价退订确认超时")
                    removed = (sent - wanted) - unsub_pending.keys()
                    if removed:
                        await send("unsubscribe","option-quotes","contracts",removed)
                        unsub_pending.update(dict.fromkeys(removed, now+10))
                    for sym in list(rejected):
                        if sym not in wanted or now>=rejected[sym]:
                            rejected.pop(sym)
                    if not quote_restricted and not unsub_pending:
                        added = wanted-sent-set(rejected)
                        if added:
                            await send("subscribe","option-quotes","contracts",added)
                            sent.update(added)
                    for channel, tickers in fixed.items():
                        due = {t for t in tickers if retry_at.get((channel,t),float("inf"))<=now}
                        if due:
                            await send("subscribe",channel,"tickers",due)
                            for t in due: retry_at.pop((channel,t),None)
                            fixed_pending[channel].update(due)
                try:
                    msg = await receive(1)
                except TimeoutError:
                    if clock()-last_message>IDLE_LIMIT:
                        raise StreamError("行情推送心跳未就绪")
                    continue
                last_message=clock()
                kind,channel=msg.get("type"),msg.get("channel")
                if kind=="ping":
                    await ws.send('{"type":"pong"}')
                    on_event({"type":"heartbeat"})
                    continue
                if channel=="option-quotes":
                    codes={s for s in (msg.get("contracts") or []) if isinstance(s,str)}
                    if kind in {"unsubscribed", "subscribe_rejected"}:
                        sent.difference_update(codes)
                        for code in codes:
                            unsub_pending.pop(code, None)
                    if kind=="subscribe_rejected":
                        if not codes:
                            # Channel-level limit/restriction; leave REST available.
                            quote_restricted=True
                            sent.clear();unsub_pending.clear()
                        else:
                            for s in codes:
                                rejected[s]=clock()+30 if msg.get("reason")=="unavailable" else float("inf")
                elif channel in fixed and kind in {"subscribed","subscribe_rejected"}:
                    codes=set(msg.get("tickers") or fixed[channel]) & fixed[channel]
                    fixed_pending[channel].difference_update(codes)
                    if kind=="subscribe_rejected" and msg.get("reason") in {"unavailable","capacity"}:
                        for t in codes:retry_at[(channel,t)]=clock()+30
                if kind in {"data","subscribed","unsubscribed","subscribe_rejected","error"}:
                    on_event(msg)
    except ConnectionClosed as exc:
        code=exc.rcvd.code if exc.rcvd else 1006
        notes={4409:"同账户已有行情连接",4009:"行情流今日出口额度已用完",4008:"行情流消费速度不足",1000:"行情流正常关闭"}
        raise StreamError(notes.get(code,f"行情连接关闭 {code}"),stop=code in {4409,4009,1000}) from None
    except InvalidStatus as exc:
        code=exc.response.status_code
        raise StreamError(f"行情握手 HTTP {code}",stop=code not in {429,500,502,503,504}) from None
    except (TimeoutError,OSError,InvalidHandshake,ValueError,TypeError):
        raise StreamError("行情推送暂未就绪") from None
