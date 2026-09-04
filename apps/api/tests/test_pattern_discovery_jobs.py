"""Pattern-discovery job API: subprocess launch, poll, 409-while-busy, Promote round-trip."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.storage.memory import STORE
from app.trading import pattern_discovery_jobs as jobs

FAKE = Path(__file__).resolve().parent / "fixtures" / "fake_pattern_discovery.py"


@pytest.fixture
def discovery_env(tmp_path, monkeypatch):
    jobs.reset_for_tests(jobs_dir=tmp_path / "jobs", script=FAKE)
    jobs.kill_all_for_tests()
    monkeypatch.delenv("PATTERN_DISCOVERY_TEST_SLEEP", raising=False)
    monkeypatch.delenv("PATTERN_DISCOVERY_TEST_FAIL", raising=False)
    yield
    jobs.kill_all_for_tests()
    jobs.reset_for_tests()
    monkeypatch.delenv("PATTERN_DISCOVERY_TEST_SLEEP", raising=False)
    monkeypatch.delenv("PATTERN_DISCOVERY_TEST_FAIL", raising=False)


def _wait_done(client: TestClient, job_id: str, timeout: float = 8.0) -> dict:
    deadline = time.time() + timeout
    last = {}
    while time.time() < deadline:
        r = client.get(f"/api/v1/trading/pattern-discovery/{job_id}")
        assert r.status_code == 200, r.text
        last = r.json()
        if last["status"] in ("DONE", "FAILED"):
            return last
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} did not finish: {last}")


def test_post_returns_immediately_then_done(discovery_env):
    t0 = time.perf_counter()
    with TestClient(app) as client:
        r = client.post(
            "/api/v1/trading/pattern-discovery",
            json={"symbols": "BTC_USDT", "lookbackDays": 7, "minSymbols": 1, "minSampleSize": 1},
        )
        elapsed = time.perf_counter() - t0
        assert r.status_code == 200, r.text
        assert elapsed < 1.0, elapsed
        body = r.json()
        assert body["status"] == "RUNNING"
        assert body["jobId"]
        done = _wait_done(client, body["jobId"])
        assert done["status"] == "DONE"
        report = done["report"]
        assert report["kind"] == "SIMULATED_HISTORICAL_OUTCOME"
        assert report["survivors"][0]["strategyPayload"]["id"] == "discovered_1"
        listed = client.get("/api/v1/trading/pattern-discovery")
        assert listed.status_code == 200
        items = listed.json()["items"]
        assert items[0]["jobId"] == body["jobId"]
        assert items[0]["status"] == "DONE"
        assert items[0]["survivorCount"] == 1


def test_second_post_while_running_is_409(discovery_env, monkeypatch):
    monkeypatch.setenv("PATTERN_DISCOVERY_TEST_SLEEP", "2")
    with TestClient(app) as client:
        first = client.post("/api/v1/trading/pattern-discovery", json={"symbols": "BTC_USDT"})
        assert first.status_code == 200, first.text
        t0 = time.perf_counter()
        second = client.post("/api/v1/trading/pattern-discovery", json={"symbols": "ETH_USDT"})
        assert time.perf_counter() - t0 < 1.0
        assert second.status_code == 409
        assert "already in progress" in second.json()["detail"]
        done = _wait_done(client, first.json()["jobId"], timeout=6.0)
        assert done["status"] == "DONE"
        third = client.post("/api/v1/trading/pattern-discovery", json={"symbols": "SOL_USDT"})
        assert third.status_code == 200, third.text
        assert _wait_done(client, third.json()["jobId"])["status"] == "DONE"


def test_failed_job_exposes_log(discovery_env, monkeypatch):
    monkeypatch.setenv("PATTERN_DISCOVERY_TEST_FAIL", "1")
    with TestClient(app) as client:
        r = client.post("/api/v1/trading/pattern-discovery", json={"symbols": "BTC_USDT"})
        assert r.status_code == 200
        done = _wait_done(client, r.json()["jobId"])
        assert done["status"] == "FAILED"
        assert "exited 2" in (done.get("error") or "")


def test_missing_job_is_404(discovery_env):
    with TestClient(app) as client:
        r = client.get("/api/v1/trading/pattern-discovery/nope")
        assert r.status_code == 404


def test_promote_round_trips_into_strategies(discovery_env):
    STORE.custom_strategies = []
    with TestClient(app) as client:
        r = client.post("/api/v1/trading/pattern-discovery", json={"symbols": "BTC_USDT"})
        done = _wait_done(client, r.json()["jobId"])
        payload = done["report"]["survivors"][0]["strategyPayload"]
        saved = client.post("/api/v1/trading/strategies", json=payload)
        assert saved.status_code == 200, saved.text
        assert saved.json()["ok"] is True
        assert saved.json()["id"] == payload["id"]
        listing = client.get("/api/v1/trading/strategies")
        assert listing.status_code == 200
        ids = [x["id"] for x in listing.json()["items"]]
        assert payload["id"] in ids
        row = next(x for x in listing.json()["items"] if x["id"] == payload["id"])
        assert row["direction"] == "LONG"
        assert row["config"]["conditions"] == payload["conditions"]


def test_real_script_help_still_exposes_json_out():
    """CLI contract unchanged: the live script still accepts --json-out and flag names the API passes."""
    script = Path(__file__).resolve().parents[3] / "scripts" / "pattern_discovery.py"
    if not script.is_file():
        pytest.skip("scripts/pattern_discovery.py not in this checkout")
    import subprocess
    import sys

    proc = subprocess.run(
        [sys.executable, str(script), "--help"],
        capture_output=True,
        text=True,
        timeout=30,
        cwd=str(script.parent.parent),
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
    )
    assert proc.returncode == 0, proc.stderr
    help_text = proc.stdout + proc.stderr
    for flag in (
        "--symbols",
        "--timeframe",
        "--lookback-days",
        "--forward-bars",
        "--favorable-return",
        "--json-out",
        "--report",
        "--min-sample-size",
        "--baseline-multiple",
    ):
        assert flag in help_text, flag
