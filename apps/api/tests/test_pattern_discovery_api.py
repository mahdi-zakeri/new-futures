"""Pattern-discovery job API: subprocess launch, poll, 409, promote."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.storage.memory import STORE
from app.trading import pattern_discovery_jobs as jobs

FAKE = Path(__file__).parent / "fixtures" / "fake_pattern_discovery.py"
ROOT = Path(__file__).resolve().parents[3]
REAL_SCRIPT = ROOT / "scripts" / "pattern_discovery.py"


@pytest.fixture
def discovery(tmp_path):
    jobs.reset_for_tests(jobs_dir=tmp_path / "jobs", script=FAKE)
    os.environ.pop("PATTERN_DISCOVERY_TEST_SLEEP", None)
    os.environ.pop("PATTERN_DISCOVERY_TEST_FAIL", None)
    yield
    jobs.kill_all_for_tests()
    jobs.reset_for_tests()
    os.environ.pop("PATTERN_DISCOVERY_TEST_SLEEP", None)
    os.environ.pop("PATTERN_DISCOVERY_TEST_FAIL", None)


def _wait(client: TestClient, job_id: str, timeout: float = 8.0) -> dict:
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout:
        r = client.get(f"/api/v1/trading/pattern-discovery/{job_id}")
        assert r.status_code == 200
        last = r.json()
        if last["status"] in ("DONE", "FAILED"):
            return last
        time.sleep(0.08)
    raise AssertionError(f"job {job_id} did not finish: {last}")


def test_post_returns_immediately_then_done(discovery):
    os.environ["PATTERN_DISCOVERY_TEST_SLEEP"] = "0.4"
    with TestClient(app) as client:
        t0 = time.perf_counter()
        r = client.post(
            "/api/v1/trading/pattern-discovery",
            json={"symbols": "BTC_USDT", "lookbackDays": 7, "minSymbols": 1, "minSampleSize": 1},
        )
        elapsed = time.perf_counter() - t0
        assert r.status_code == 200, r.text
        assert elapsed < 1.0
        body = r.json()
        assert body["status"] == "RUNNING"
        job_id = body["jobId"]
        mid = client.get(f"/api/v1/trading/pattern-discovery/{job_id}")
        assert mid.status_code == 200
        assert mid.json()["status"] in ("RUNNING", "DONE")
        done = _wait(client, job_id)
        assert done["status"] == "DONE"
        survivors = done["report"]["survivors"]
        assert survivors[0]["strategyPayload"]["id"] == "discovered_1"
        assert survivors[0]["winRate"] == pytest.approx(0.42)
        listed = client.get("/api/v1/trading/pattern-discovery")
        assert listed.status_code == 200
        ids = [x["jobId"] for x in listed.json()["items"]]
        assert job_id in ids


def test_second_post_while_running_is_409(discovery):
    os.environ["PATTERN_DISCOVERY_TEST_SLEEP"] = "1.2"
    with TestClient(app) as client:
        a = client.post("/api/v1/trading/pattern-discovery", json={"symbols": "BTC_USDT"})
        assert a.status_code == 200
        b = client.post("/api/v1/trading/pattern-discovery", json={"symbols": "ETH_USDT"})
        assert b.status_code == 409
        assert "already in progress" in b.json()["detail"]
        _wait(client, a.json()["jobId"], timeout=10)


def test_promote_round_trips_into_strategies(discovery):
    with TestClient(app) as client:
        r = client.post("/api/v1/trading/pattern-discovery", json={"symbols": "BTC_USDT"})
        assert r.status_code == 200
        done = _wait(client, r.json()["jobId"])
        payload = done["report"]["survivors"][0]["strategyPayload"]
        saved = client.post("/api/v1/trading/strategies", json=payload)
        assert saved.status_code == 200
        assert saved.json()["ok"] is True
        items = client.get("/api/v1/trading/strategies").json()["items"]
        assert any(x["id"] == payload["id"] for x in items)
    STORE.custom_strategies = [s for s in STORE.custom_strategies if s["id"] != payload["id"]]


def test_unknown_job_404(discovery):
    with TestClient(app) as client:
        r = client.get("/api/v1/trading/pattern-discovery/nope")
        assert r.status_code == 404


def test_bad_timeframe_400(discovery):
    with TestClient(app) as client:
        r = client.post("/api/v1/trading/pattern-discovery", json={"timeframe": "3h"})
        assert r.status_code == 400


def test_failed_job_surfaces_log(discovery):
    os.environ["PATTERN_DISCOVERY_TEST_FAIL"] = "1"
    with TestClient(app) as client:
        r = client.post("/api/v1/trading/pattern-discovery", json={"symbols": "BTC_USDT"})
        done = _wait(client, r.json()["jobId"])
        assert done["status"] == "FAILED"
        assert done["error"]


def test_real_script_cli_flags_unchanged():
    import subprocess
    import sys

    assert REAL_SCRIPT.is_file()
    out = subprocess.run(
        [sys.executable, str(REAL_SCRIPT), "--help"],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
        cwd=str(ROOT),
        env={**os.environ, "PYTHONPATH": str(ROOT / "apps" / "api")},
    )
    help_text = out.stdout
    for flag in (
        "--symbols",
        "--timeframe",
        "--lookback-days",
        "--json-out",
        "--report",
        "--min-sample-size",
        "--baseline-multiple",
    ):
        assert flag in help_text
