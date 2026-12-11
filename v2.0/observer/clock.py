import asyncio
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import time
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx

NY = ZoneInfo("America/New_York")


class NightwatchClock:
    """Estimate UTC at startup and advance it with the monotonic clock."""

    def __init__(self):
        self.anchor = None
        self.status = "pending"

    def now(self):
        if self.anchor is None:
            return time.time()
        server_at, received_at = self.anchor
        return server_at + (time.monotonic() - received_at)

    def diagnostics(self):
        return {
            "status": self.status,
            "offset_seconds": round(self.now() - time.time(), 2) if self.anchor else None,
        }

    async def calibrate(self, origin, *, transport=None):
        self.anchor = None
        self.status = "local_fallback"
        try:
            async with asyncio.timeout(6), httpx.AsyncClient(
                base_url=origin, timeout=2, follow_redirects=False, transport=transport,
            ) as client:
                for method in ("HEAD", "HEAD", "GET"):
                    sent_at = time.monotonic()
                    try:
                        async with client.stream(
                            method, "/v1/discover", params={"clock_probe": uuid4().hex},
                            headers={"Cache-Control": "no-cache, no-store"},
                        ) as response:
                            received_at = time.monotonic()
                            headers = response.headers
                            if (not (response.is_success or response.is_client_error)
                                    or headers.get("Age", "0").strip() != "0"):
                                continue
                    except httpx.RequestError:
                        continue
                    rtt = received_at - sent_at
                    if rtt > 1.5:
                        continue
                    try:
                        server_date = parsedate_to_datetime(headers.get("Date", ""))
                        if server_date.utcoffset() != timedelta(0):
                            continue
                        # HTTP Date has one-second resolution. Use its midpoint and
                        # estimate inbound transit as half the measured round trip.
                        server_at = server_date.timestamp() + .5 + rtt / 2
                    except (ValueError, OverflowError, OSError):
                        continue
                    if abs(server_at - time.time()) > 300:
                        continue
                    self.anchor = server_at, received_at
                    self.status = "calibrated"
                    return
        except TimeoutError:
            pass


class Calendar:
    """XNYS holiday/early-close calendar; missing dependency blocks live decisions."""
    def __init__(self, demo=False):
        self.demo = demo
        self.cached = {}
        self.cal = None
        try:
            import exchange_calendars as xc
            self.cal = xc.get_calendar("XNYS")
        except (ImportError, ValueError):
            pass

    def session(self, now):
        local = now.astimezone(NY)
        day = local.date().isoformat()
        if day in self.cached:
            return self.cached[day]
        result = {"date": day, "open": None, "close": None,
                  "previous": None, "verified": False, "note": "交易日历未就绪"}
        if self.cal is not None:
            try:
                if not self.cal.is_session(day):
                    result.update(verified=True, note="非交易日")
                else:
                    result.update(
                        open=self.cal.session_open(day).to_pydatetime(),
                        close=self.cal.session_close(day).to_pydatetime(),
                        previous=str(self.cal.previous_session(day).date()),
                        verified=True, note="XNYS 日历（含半日市）",
                    )
            except Exception:
                result["note"] = "超出本地日历覆盖；方向判断暂停"
        if self.demo and not result["close"]:
            prev = local.date() - timedelta(days=1)
            while prev.weekday() >= 5:
                prev -= timedelta(days=1)
            result.update(open=local.replace(hour=9, minute=30, second=0, microsecond=0),
                          close=local.replace(hour=16, minute=0, second=0, microsecond=0),
                          previous=prev.isoformat(), verified=True, note="演示专用时钟")
        self.cached[day] = result
        return result


def utcnow():
    return datetime.now(timezone.utc)
