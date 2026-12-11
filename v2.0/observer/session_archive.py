"""Local per-session observations. Disk and sync work run off the market loop."""
import asyncio
from datetime import datetime
import json
from pathlib import Path
import shutil
from zipfile import ZipFile, ZIP_DEFLATED

from .clock import NY

CLOSE_GRACE = 120


def archive_json(value, **options):
    try:
        return json.dumps(value, ensure_ascii=False, allow_nan=False, **options)
    except ValueError:
        # Preserve valid fields when a provider's optional number is NaN or infinite.
        clean = json.loads(json.dumps(value), parse_constant=lambda _: None)
        return json.dumps(clean, ensure_ascii=False, allow_nan=False, **options)


class SessionArchive:
    def __init__(self, root, calendar, started, run_id, version):
        self.root, self.calendar, self.started = Path(root), calendar, started
        self.run_id, self.version = run_id, version
        self.day = self.path = self.output = None
        self.start = self.end = None
        self.last_summary = None
        self.pending = []
        self.seen = {}
        self.last_frame = None
        self.last_decision = None
        self.counts = {}
        self.state = "等待采集"
        self.sync_state = "未配置同步"
        self.synced = None
        self.finished = False
        self.lock = asyncio.Lock()
        self.retry_at=0

    def status(self):
        return dict(state=self.state, sync=self.sync_state, start=self.start, close=self.end,
                    grace=CLOSE_GRACE, file=self.output.name if self.output else None,
                    counts=dict(self.counts))

    def prepare(self, now):
        s = self.calendar(now)
        if not s.get("verified") or not s.get("open") or not s.get("close"):
            return False
        opened, end = s["open"].timestamp(), s["close"].timestamp()
        if not opened <= now < end+CLOSE_GRACE:
            return False
        if self.day != s["date"]:
            if self.path and not self.finished:
                return False
            self.day, self.start, self.end = s["date"], max(self.started, opened), end
            self.path = self.root / self.day / (self.run_id[:12]+".jsonl")
            self.output = None
            self.finished = False
            self.seen.clear(); self.counts.clear()
            self.last_frame = self.last_decision = None
            self.last_summary=None
            self.state, self.sync_state = "采集中", "等待归档"
        return not self.finished

    def record(self, channel, now, data, *, source_at=None, identity=None):
        if not self.prepare(now):
            return
        if source_at is not None and not self.start <= source_at <= self.end:
            return
        if now >= self.end and channel != "flow":
            return
        if identity is not None:
            key = (channel, identity)
            if self.seen.get(key) == data:
                return
            self.seen[key] = data
        self.pending.append(dict(type=channel, received_at=now,
                                 tail=(self.end-1800 <= (source_at if source_at is not None else now) <= self.end),
                                 data=data))
        self.counts[channel] = self.counts.get(channel, 0)+1

    def flow(self, row, now):
        # Store observed aggregate revisions, not a claim to a complete tape.
        from .nightwatch import stamp, contract
        ts=stamp(row.get("occurred_at"))
        if ts is None or not isinstance(row.get("aggregate_id"),str) or not contract(row.get("contract_symbol"),self.calendar(now)["date"]):
            return
        names=("aggregate_id","contract_symbol","occurred_at","session_date","contracts",
               "premium_usd","nbbo_bid_usd","nbbo_ask_usd","side","print_count","last_fill_usd",
               "underlying_price_usd","avg_fill_usd")
        self.record("flow",now,{k:row.get(k) for k in names},source_at=ts,identity=row["aggregate_id"])

    def gex(self, data, meta, now):
        from .nightwatch import stamp
        ts=stamp(data.get("snapshot_at"))
        if ts is not None:
            summary=data.get("summary") or {}
            fields=("total_gex_usd","king_strike_usd","major_positive_strike_usd","major_negative_strike_usd","gamma_flip_usd","call_wall_strike_usd","put_wall_strike_usd")
            nodes=[{k:r.get(k) for k in ("strike_usd","net_gex_usd","rank","relative_strength","node_type")}
                   for r in (data.get("strikes") or []) if isinstance(r,dict)]
            self.record("gex",now,dict(snapshot_at=data["snapshot_at"],state=data.get("state"),
                       spot=data.get("spot_usd"),summary={k:summary.get(k) for k in fields},strikes=nodes,
                       input_age=meta.get("data_freshness_seconds")),source_at=ts,
                       identity=data["snapshot_at"])

    def frame(self, f):
        now=f["time"]
        if not f["market_open"] or not self.prepare(now):
            return
        b=f["playbook"];x=f.get("tail_space",{});a=f["api"]
        p=b.get("price_preview") or {}
        candidate=f.get("tail_candidate")
        leg = x.get("leg") or {}
        decision=(b["direction"],p.get("side"),p.get("tier"),p.get("label"),b.get("pin",{}).get("state"),
                  x.get("label"),leg.get("kind"),leg.get("side"),(candidate or {}).get("id"))
        if self.last_frame is not None and now-self.last_frame<1 and decision==self.last_decision:
            return
        self.last_frame,self.last_decision=now,decision
        self.last_summary=dict(at=now,spot=f["spot"],spot_at=f["spot_at"],direction=b["direction"],price_preview=p,marks=x.get("marks",{}),candidate=candidate,gex_available=f["gex"]["available"],flow_gap=a["flow_gap"])
        self.record("assessment",now,dict(spot=f["spot"],spot_at=f["spot_at"],spot_label=f.get("spot_label"),
            healthy=f["healthy"],direction=b["direction"],scores=b["scores"],evidence=b["evidence"],
            price_preview=p,pin=b.get("pin"),reference=b.get("reference"),candidate=candidate,
            tail_space=x,quote_coverage=f["quote_coverage"],flow_gap=a["flow_gap"],
            flow_transport=a["flow_transport"],flow_age=a["flow_age_seconds"],
            gex_available=f["gex"]["available"],gex_source_at=f["gex"].get("source_at"),
            gex_content_age=f["gex"].get("content_age_seconds"),market_context=f.get("market_context"),
            near_flow=f.get("near_flow"),multi_leg=f.get("multi_leg"),observed=f["observed_volume"]))
        for row in f["signals"]:
            self.record("signal",now,dict(row),source_at=row["last_ts"],identity=row["id"])

    def _append(self, path, rows):
        path.parent.mkdir(parents=True,exist_ok=True)
        payload="".join(archive_json(row,separators=(",",":"))+"\n" for row in rows).encode("utf-8")
        with path.open("ab") as fp:
            before=fp.tell()
            try:
                fp.write(payload)
                fp.flush()
            except OSError:
                fp.truncate(before)
                raise

    async def flush(self):
        if not self.pending:return
        rows,self.pending=self.pending,[]
        try:
            await asyncio.to_thread(self._append,self.path,rows)
        except (OSError,ValueError):
            self.pending=rows+self.pending
            self.state="写入失败 · 本地数据待保存"

    def _pack(self, path, output, meta):
        temp=output.with_suffix(".zip.tmp")
        with ZipFile(temp,"w",ZIP_DEFLATED,compresslevel=5) as z:
            z.writestr("session.json",archive_json(meta,indent=2))
            z.write(path,"observations.jsonl")
        temp.replace(output)

    async def finish(self, now, manual=False):
        async with self.lock:
            if self.path is None or self.finished or not self.counts:return
            if not manual and now<self.end+CLOSE_GRACE:return
            self.state="正在保存"
            await self.flush()
            if self.pending:return
            output=self.path.with_suffix(".zip")
            meta=dict(version=self.version,day_et=self.day,run_id=self.run_id,
                      collection_start=self.start,scheduled_close=self.end,tail_start=self.end-1800,
                      finalized_at=now,close_grace_seconds=CLOSE_GRACE,
                      ended_early=now<self.end,grace_completed=now>=self.end+CLOSE_GRACE,counts=dict(self.counts),
                      last_assessment=self.last_summary,
                      scope="本机实际观察样本；非完整市场逐笔；收盘后仅归档收盘及以前的晚到 Flow。")
            try:
                await asyncio.to_thread(self._pack,self.path,output,meta)
            except OSError:
                self.state="归档失败 · 原始记录仍在本机"
                return
            self.output=output
            self.finished=True
            self.seen.clear()
            self.state="已保存复盘包"
            await self.sync()

    def _copy(self, path):
        # Folder selection is a local user action. Do not create an assumed
        # disconnected drive root or report cloud completion from a local copy.
        destination=Path((self.root/"sync-folder.txt").read_text(encoding="utf-8-sig").strip())
        if not destination.is_absolute() or not destination.is_dir():
            raise OSError("Drive folder unavailable")
        target=destination/path.parent.name/path.name
        target.parent.mkdir(parents=True,exist_ok=True)
        temp=target.with_suffix(".zip.tmp")
        shutil.copyfile(path,temp)
        temp.replace(target)
        return target

    def _sync_pending(self):
        destination=Path((self.root/"sync-folder.txt").read_text(encoding="utf-8-sig").strip())
        if not destination.is_absolute() or not destination.is_dir():raise OSError("Drive folder unavailable")
        for path in self.root.glob("*/*.zip"):
            target=destination/path.parent.name/path.name
            if not target.is_file() or target.stat().st_size!=path.stat().st_size:
                self._copy(path)

    async def sync(self):
        if not self.output or self.synced==self.output:return
        if not (self.root/"sync-folder.txt").is_file():
            self.sync_state="未配置 Google Drive 同步目录"
            return
        try:
            await asyncio.to_thread(self._copy,self.output)
        except (OSError,UnicodeError):
            self.sync_state="同步目录暂不可用 · 本地已保存"
        else:
            self.synced=self.output
            self.sync_state="已交给 Google Drive · 云端状态看客户端"

    async def tick(self, now):
        async with self.lock:
            if self.path and not self.finished:
                await self.flush()
                if self.end<=now<self.end+CLOSE_GRACE and not self.pending:
                    self.state="收盘 · 等待晚到成交"
        await self.finish(now)
        if now>=self.retry_at:
            self.retry_at=now+30
            if self.finished and self.output!=self.synced:await self.sync()
            # Previously finalized local packages survive restart or unavailable Drive.
            if (self.root/"sync-folder.txt").is_file():
                try:await asyncio.to_thread(self._sync_pending)
                except (OSError,UnicodeError):pass
