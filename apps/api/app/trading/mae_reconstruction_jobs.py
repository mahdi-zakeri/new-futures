"""Launch scripts/reconstruct_mae.py as an isolated subprocess and track job status.

Structurally mirrors app/trading/pattern_discovery_jobs.py exactly (lock file, per-job
meta.json, harvest()/list_jobs()/get_job(), Popen-via-asyncio-subprocess only to reap the
child) — a new, parallel module for the MAE-reconstruction job rather than edits to that file,
so this doesn't collide with pattern discovery's own concurrent job lifecycle. See that
module's own docstring for the full reasoning behind this shape; not repeated here.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import orjson

from app.config import get_settings

_PROCS: dict[str, asyncio.subprocess.Process] = {}
_LOGS: dict[str, Any] = {}
_jobs_dir_override: Path | None = None
_script_override: Path | None = None
_start_lock: asyncio.Lock | None = None


class ReconstructionBusy(Exception):
    """An MAE-reconstruction subprocess is already RUNNING."""


class ReconstructionUnavailable(Exception):
    """Script path cannot be resolved on this host."""


def reset_for_tests(*, jobs_dir: Path | None = None, script: Path | None = None) -> None:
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
        if (p / "scripts" / "reconstruct_mae.py").is_file():
            return p
    cwd = Path.cwd()
    if (cwd / "scripts" / "reconstruct_mae.py").is_file():
        return cwd
    return None


def script_path() -> Path:
    if _script_override is not None:
        return _script_override
    settings = get_settings()
    configured = (getattr(settings, "mae_reconstruction_script", "") or "").strip()
    if configured:
        p = Path(configured)
        if p.is_file():
            return p
        raise ReconstructionUnavailable(f"MAE_RECONSTRUCTION_SCRIPT is not a file: {configured}")
    root = _repo_root()
    if root is not None:
        return root / "scripts" / "reconstruct_mae.py"
    docker = Path("/app/scripts/reconstruct_mae.py")
    if docker.is_file():
        return docker
    raise ReconstructionUnavailable(
        "reconstruct_mae.py was not found on this API host. Mount scripts/ or set MAE_RECONSTRUCTION_SCRIPT."
    )


def jobs_dir() -> Path:
    if _jobs_dir_override is not None:
        d = _jobs_dir_override
        d.mkdir(parents=True, exist_ok=True)
        return d
    root = _repo_root()
    d = (root / "data" / "mae_reconstruction_jobs") if root is not None else Path("/tmp/mae_reconstruction_jobs")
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
        rec["computed"] = report.get("computed")
        rec["skipped"] = report.get("skipped")
        rec["total"] = report.get("total")
        rec["runtimeS"] = report.get("runtimeS")
    else:
        rec["status"] = "FAILED"
        tail = _log_tail(rec.get("logPath"))
        if returncode not in (None, 0):
            rec["error"] = f"reconstruct_mae.py exited {returncode}" + (f"\n{tail}" if tail else "")
        else:
            rec["error"] = tail or "reconstruct_mae.py finished without a JSON report"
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
    return {
        "jobId": rec.get("jobId"),
        "status": rec.get("status"),
        "startedAt": rec.get("startedAt"),
        "finishedAt": rec.get("finishedAt"),
        "elapsedS": rec.get("elapsedS"),
        "computed": rec.get("computed"),
        "skipped": rec.get("skipped"),
        "total": rec.get("total"),
        "error": rec.get("error") if rec.get("status") == "FAILED" else None,
    }


def _child_env() -> dict[str, str]:
    env = dict(os.environ)
    api_root = Path(__file__).resolve().parents[2]  # apps/api
    existing = env.get("PYTHONPATH", "")
    parts = [str(api_root)]
    if existing:
        parts.append(existing)
    env["PYTHONPATH"] = os.pathsep.join(parts)
    return env


async def start_job(trades: list[dict[str, Any]]) -> dict[str, Any]:
    async with _ensure_lock():
        busy = running_job()
        if busy:
            raise ReconstructionBusy(str(busy.get("jobId") or ""))
        script = script_path()
        if not script.is_file():
            raise ReconstructionUnavailable(f"reconstruct_mae.py not found at {script}")

        job_id = uuid.uuid4().hex[:12]
        d = jobs_dir()
        trades_path = d / f"{job_id}.trades.json"
        json_path = d / f"{job_id}.report.json"
        log_path = d / f"{job_id}.log"
        trades_path.write_text(json.dumps(trades))
        started = time.time()
        rec: dict[str, Any] = {
            "jobId": job_id,
            "status": "RUNNING",
            "startedAt": started,
            "finishedAt": None,
            "pid": None,
            "tradeCount": len(trades),
            "error": None,
            "computed": None,
            "skipped": None,
            "total": None,
            "jsonPath": str(json_path),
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
                "--trades-file",
                str(trades_path),
                "--json-out",
                str(json_path),
                cwd=str(cwd),
                stdout=log_f,
                stderr=asyncio.subprocess.STDOUT,
                env=_child_env(),
            )
        except Exception as exc:
            log_f.close()
            rec["status"] = "FAILED"
            rec["finishedAt"] = time.time()
            rec["error"] = f"failed to spawn reconstruct_mae.py: {exc}"
            _write_meta(rec)
            _lock_path().unlink(missing_ok=True)
            raise

        rec["pid"] = proc.pid
        _write_meta(rec)
        _PROCS[job_id] = proc
        _LOGS[job_id] = log_f
        rec["elapsedS"] = 0.0
        return rec
