"""MAE-reconstruction job wrapper: subprocess launch, poll to DONE/FAILED, busy-while-running.
Mirrors test_pattern_discovery_jobs.py's approach (a fake script fixture, no real network
calls) for app/trading/mae_reconstruction_jobs.py — the new, parallel job module (see that
module's own docstring for why it isn't a refactor of pattern_discovery_jobs.py)."""

from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path

import pytest

from app.trading import mae_reconstruction_jobs as jobs

FAKE = Path(__file__).resolve().parent / "fixtures" / "fake_reconstruct_mae.py"

TRADES = [
    {"id": "t1", "symbol": "BTC_USDT", "direction": "LONG", "entryTime": 1_700_000_000, "exitTime": 1_700_003_600, "entryPrice": 100.0},
    {"id": "t2", "symbol": "ETH_USDT", "direction": "SHORT", "entryTime": 1_700_000_000, "exitTime": 1_700_003_600, "entryPrice": 50.0},
]


@pytest.fixture
def mae_env(tmp_path, monkeypatch):
    jobs.reset_for_tests(jobs_dir=tmp_path / "jobs", script=FAKE)
    jobs.kill_all_for_tests()
    monkeypatch.delenv("MAE_RECONSTRUCTION_TEST_SLEEP", raising=False)
    monkeypatch.delenv("MAE_RECONSTRUCTION_TEST_FAIL", raising=False)
    yield
    jobs.kill_all_for_tests()
    jobs.reset_for_tests()
    monkeypatch.delenv("MAE_RECONSTRUCTION_TEST_SLEEP", raising=False)
    monkeypatch.delenv("MAE_RECONSTRUCTION_TEST_FAIL", raising=False)


async def _wait_done(job_id: str, timeout: float = 8.0) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        last = jobs.get_job(job_id) or {}
        if last.get("status") in ("DONE", "FAILED"):
            return last
        await asyncio.sleep(0.05)
    raise AssertionError(f"job {job_id} did not finish: {last}")


def test_start_job_runs_then_completes_done(mae_env):
    async def run():
        rec = await jobs.start_job(TRADES)
        assert rec["status"] == "RUNNING"
        assert rec["jobId"]
        assert rec["tradeCount"] == 2
        done = await _wait_done(rec["jobId"])
        assert done["status"] == "DONE"
        assert done["computed"] == 2
        assert done["skipped"] == 0
        report = done["report"]
        assert report["results"]["t1"]["mfe"] == 12.34
        assert report["results"]["t2"]["maePct"] == 0.02

    asyncio.run(run())


def test_start_job_fails_cleanly(mae_env, monkeypatch):
    monkeypatch.setenv("MAE_RECONSTRUCTION_TEST_FAIL", "1")

    async def run():
        rec = await jobs.start_job(TRADES)
        done = await _wait_done(rec["jobId"])
        assert done["status"] == "FAILED"
        assert "fake reconstruction forced failure" in (done.get("error") or "")

    asyncio.run(run())


def test_start_job_busy_while_running(mae_env, monkeypatch):
    monkeypatch.setenv("MAE_RECONSTRUCTION_TEST_SLEEP", "2")

    async def run():
        first = await jobs.start_job(TRADES)
        assert first["status"] == "RUNNING"
        with pytest.raises(jobs.ReconstructionBusy):
            await jobs.start_job(TRADES)
        # Let the sleeping job finish so the fixture teardown can clean up.
        await _wait_done(first["jobId"], timeout=6.0)

    asyncio.run(run())


def test_list_jobs_and_get_job(mae_env):
    async def run():
        rec = await jobs.start_job(TRADES)
        await _wait_done(rec["jobId"])
        items = jobs.list_jobs()
        assert any(i["jobId"] == rec["jobId"] for i in items)
        assert jobs.get_job("does-not-exist") is None

    asyncio.run(run())


def test_trades_file_written_and_passed_to_script(mae_env, tmp_path):
    """The job wrapper must persist the trades list to disk (the script reads --trades-file,
    it never calls the live account API itself)."""

    async def run():
        rec = await jobs.start_job(TRADES)
        await _wait_done(rec["jobId"])
        written = list((tmp_path / "jobs").glob(f"{rec['jobId']}.trades.json"))
        assert written, os.listdir(tmp_path / "jobs")

    asyncio.run(run())
