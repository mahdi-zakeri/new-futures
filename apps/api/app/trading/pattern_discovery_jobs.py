"""Launch scripts/pattern_discovery.py as an isolated subprocess and track job status.

Discovery is CPU-bound and fetches remote history — never run it on the API event loop.
Status records are file-backed so a DONE report survives an API restart. An in-process
Popen/asyncio subprocess handle is used only to reap the child. Today's deploy is a
single uvicorn worker (no --workers); the RUNNING lock file is the cross-request mutex
and would still be the right primitive if workers were added later.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import orjson

from app.config import get_settings
from app.trading.features import TF_MAP

_PROCS: dict[str, asyncio.subprocess.Process] = {}
_LOGS: dict[str, Any] = {}
_jobs_dir_override: Path | None = None
_script_override: Path | None = None
_start_lock: asyncio.Lock | None = None


class DiscoveryBusy(Exception):
    """A discovery subprocess is already RUNNING."""


class DiscoveryUnavailable(Exception):
    """Script path cannot be resolved on this host."""


def reset_for_tests(*, jobs_dir: Path | None = None, script: Path | None = None) -> None:
    """Replace job dir / script and drop in-process handles. Tests only."""
    global _jobs_dir_override, _script_override, _start_lock
    _PROCS.clear()
    for fh in _LOGS.values():
        try:
            fh.close()
        except Exception:
            pass
    _LOGS.clear()
    _jobs_dir_override = jobs_dir
    _script_override = script
    _start_lock = None


def kill_all_for_tests() -> None:
    for job_id, proc in list(_PROCS.items()):
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        fh = _LOGS.pop(job_id, None)
        if fh is not None:
            try:
                fh.close()
            except Exception:
                pass
    _PROCS.clear()
    lock = _lock_path()
    if lock.exists():
        lock.unlink(missing_ok=True)


def _ensure_lock() -> asyncio.Lock:
    global _start_lock
    if _start_lock is None:
        _start_lock = asyncio.Lock()
    return _start_lock


def _repo_root() -> Path | None:
    here = Path(__file__).resolve()
    for p in [here.parent, *here.parents]:
        if (p / "scripts" / "pattern_discovery.py").is_file():
            return p
    cwd = Path.cwd()
    if (cwd / "scripts" / "pattern_discovery.py").is_file():
        return cwd
    return None


def script_path() -> Path:
    if _script_override is not None:
        return _script_override
    settings = get_settings()
    configured = (settings.pattern_discovery_script or "").strip()
    if configured:
        p = Path(configured)
        if p.is_file():
            return p
        raise DiscoveryUnavailable(f"PATTERN_DISCOVERY_SCRIPT is not a file: {configured}")
    root = _repo_root()
    if root is not None:
        return root / "scripts" / "pattern_discovery.py"
    docker = Path("/app/scripts/pattern_discovery.py")
    if docker.is_file():
        return docker
    raise DiscoveryUnavailable(
        "pattern_discovery.py was not found on this API host. Mount scripts/ or set PATTERN_DISCOVERY_SCRIPT."
    )


def jobs_dir() -> Path:
    if _jobs_dir_override is not None:
        d = _jobs_dir_override
        d.mkdir(parents=True, exist_ok=True)
        return d
    settings = get_settings()
    configured = (settings.pattern_discovery_jobs_dir or "").strip()
    if configured:
        d = Path(configured)
        d.mkdir(parents=True, exist_ok=True)
        return d
    root = _repo_root()
    d = (root / "data" / "pattern_discovery_jobs") if root is not None else Path("/tmp/pattern_discovery_jobs")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _lock_path() -> Path:
    return jobs_dir() / "RUNNING.lock"


def _meta_path(job_id: str) -> Path:
    return jobs_dir() / f"{job_id}.meta.json"


def _write_meta(rec: dict[str, Any]) -> None:
    _meta_path(str(rec["jobId"])).write_bytes(orjson.dumps(rec))


def _read_meta(job_id: str) -> dict[str, Any] | None:
    path = _meta_path(job_id)
    if not path.is_file():
        return None
    try:
        rec = orjson.loads(path.read_bytes())
    except orjson.JSONDecodeError:
        return None
    return rec if isinstance(rec, dict) else None


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _log_tail(path: str | None, limit: int = 4000) -> str:
    if not path:
        return ""
    p = Path(path)
    if not p.is_file():
        return ""
    try:
        data = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return data[-limit:]


def _load_report(path: str | None) -> dict[str, Any] | None:
    if not path:
        return None
    p = Path(path)
    if not p.is_file():
        return None
    try:
        raw = orjson.loads(p.read_bytes())
    except orjson.JSONDecodeError:
        return None
    return raw if isinstance(raw, dict) else None


def harvest(job_id: str) -> dict[str, Any] | None:
    rec = _read_meta(job_id)
    if rec is None:
        return None
    if rec.get("status") != "RUNNING":
        return rec

    proc = _PROCS.get(job_id)
    still_running = False
    returncode: int | None = None
    if proc is not None:
        returncode = proc.returncode
        still_running = returncode is None
    else:
        pid = int(rec.get("pid") or 0)
        still_running = _pid_alive(pid)

    if still_running:
        rec["elapsedS"] = time.time() - float(rec.get("startedAt") or time.time())
        return rec

    fh = _LOGS.pop(job_id, None)
    if fh is not None:
        try:
            fh.close()
        except Exception:
            pass
    _PROCS.pop(job_id, None)

    report = _load_report(rec.get("jsonPath"))
    finished = time.time()
    rec["finishedAt"] = finished
    rec["elapsedS"] = finished - float(rec.get("startedAt") or finished)
    rec["returncode"] = returncode
    if report is not None and (returncode is None or returncode == 0):
        rec["status"] = "DONE"
        rec["error"] = None
        rec["survivorCount"] = len(report.get("survivors") or [])
        rec["runtimeS"] = report.get("runtimeS")
        rec["totalCandidatesEvaluated"] = report.get("totalCandidatesEvaluated")
    else:
        rec["status"] = "FAILED"
        tail = _log_tail(rec.get("logPath"))
        if returncode not in (None, 0):
            rec["error"] = f"pattern_discovery.py exited {returncode}" + (f"\n{tail}" if tail else "")
        else:
            rec["error"] = tail or "pattern_discovery.py finished without a JSON report"
    _write_meta(rec)
    lock = _lock_path()
    if lock.is_file() and lock.read_text(encoding="utf-8").strip() == job_id:
        lock.unlink(missing_ok=True)
    return rec


def harvest_all() -> None:
    for path in jobs_dir().glob("*.meta.json"):
        job_id = path.name[: -len(".meta.json")]
        harvest(job_id)


def running_job() -> dict[str, Any] | None:
    harvest_all()
    lock = _lock_path()
    if lock.is_file():
        jid = lock.read_text(encoding="utf-8").strip()
        rec = harvest(jid) if jid else None
        if rec and rec.get("status") == "RUNNING":
            return rec
        lock.unlink(missing_ok=True)
    for path in jobs_dir().glob("*.meta.json"):
        rec = harvest(path.name[: -len(".meta.json")])
        if rec and rec.get("status") == "RUNNING":
            return rec
    return None


def list_jobs(*, limit: int = 50) -> list[dict[str, Any]]:
    harvest_all()
    items: list[dict[str, Any]] = []
    for path in jobs_dir().glob("*.meta.json"):
        rec = _read_meta(path.name[: -len(".meta.json")])
        if not rec:
            continue
        items.append(_summary(rec))
    items.sort(key=lambda r: float(r.get("startedAt") or 0), reverse=True)
    return items[:limit]


def get_job(job_id: str) -> dict[str, Any] | None:
    rec = harvest(job_id)
    if rec is None:
        return None
    out = dict(rec)
    out["elapsedS"] = time.time() - float(rec.get("startedAt") or time.time()) if rec.get("status") == "RUNNING" else rec.get("elapsedS")
    if rec.get("status") == "DONE":
        out["report"] = _load_report(rec.get("jsonPath"))
    return out


def _summary(rec: dict[str, Any]) -> dict[str, Any]:
    cfg = rec.get("config") or {}
    return {
        "jobId": rec.get("jobId"),
        "status": rec.get("status"),
        "startedAt": rec.get("startedAt"),
        "finishedAt": rec.get("finishedAt"),
        "elapsedS": rec.get("elapsedS"),
        "survivorCount": rec.get("survivorCount"),
        "error": rec.get("error") if rec.get("status") == "FAILED" else None,
        "config": {
            "symbols": cfg.get("symbols"),
            "timeframe": cfg.get("timeframe"),
            "lookbackDays": cfg.get("lookbackDays"),
            "forwardBars": cfg.get("forwardBars"),
        },
    }


def _argv(config: dict[str, Any], *, json_path: Path, report_path: Path) -> list[str]:
    argv = [
        "--symbols",
        str(config["symbols"]),
        "--timeframe",
        str(config["timeframe"]),
        "--lookback-days",
        str(int(config["lookbackDays"])),
        "--forward-bars",
        str(int(config["forwardBars"])),
        "--favorable-return",
        str(float(config["favorableReturn"])),
        "--warmup",
        str(int(config["warmup"])),
        "--max-conditions",
        str(int(config["maxConditions"])),
        "--min-sample-size",
        str(int(config["minSampleSize"])),
        "--min-symbols",
        str(int(config["minSymbols"])),
        "--baseline-multiple",
        str(float(config["baselineMultiple"])),
        "--is-bars",
        str(int(config["isBars"])),
        "--oos-bars",
        str(int(config["oosBars"])),
        "--report-top-n",
        str(int(config["reportTopN"])),
        "--json-out",
        str(json_path),
        "--report",
        str(report_path),
    ]
    cache = str(config.get("cache") or "").strip()
    if cache:
        argv += ["--cache", cache]
    return argv


def _child_env() -> dict[str, str]:
    env = dict(os.environ)
    api_root = Path(__file__).resolve().parents[2]  # apps/api
    existing = env.get("PYTHONPATH", "")
    parts = [str(api_root)]
    if existing:
        parts.append(existing)
    env["PYTHONPATH"] = os.pathsep.join(parts)
    return env


async def start_job(config: dict[str, Any]) -> dict[str, Any]:
    tf = str(config.get("timeframe") or "")
    if tf not in TF_MAP:
        raise ValueError(f"timeframe must be one of {sorted(TF_MAP)}")

    async with _ensure_lock():
        busy = running_job()
        if busy:
            raise DiscoveryBusy(str(busy.get("jobId") or ""))
        script = script_path()
        if not script.is_file():
            raise DiscoveryUnavailable(f"pattern_discovery.py not found at {script}")

        job_id = uuid.uuid4().hex[:12]
        d = jobs_dir()
        json_path = d / f"{job_id}.report.json"
        report_path = d / f"{job_id}.report.md"
        log_path = d / f"{job_id}.log"
        started = time.time()
        rec: dict[str, Any] = {
            "jobId": job_id,
            "status": "RUNNING",
            "startedAt": started,
            "finishedAt": None,
            "pid": None,
            "config": config,
            "error": None,
            "survivorCount": None,
            "jsonPath": str(json_path),
            "reportPath": str(report_path),
            "logPath": str(log_path),
        }
        _write_meta(rec)
        _lock_path().write_text(job_id, encoding="utf-8")

        log_f = open(log_path, "wb")  # noqa: SIM115 — kept open until harvest
        cwd = _repo_root() or script.parent.parent
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable,
                str(script),
                *_argv(config, json_path=json_path, report_path=report_path),
                cwd=str(cwd),
                stdout=log_f,
                stderr=asyncio.subprocess.STDOUT,
                env=_child_env(),
            )
        except Exception as exc:
            log_f.close()
            rec["status"] = "FAILED"
            rec["finishedAt"] = time.time()
            rec["error"] = f"failed to spawn pattern_discovery.py: {exc}"
            _write_meta(rec)
            _lock_path().unlink(missing_ok=True)
            raise

        rec["pid"] = proc.pid
        _write_meta(rec)
        _PROCS[job_id] = proc
        _LOGS[job_id] = log_f
        rec["elapsedS"] = 0.0
        return rec
