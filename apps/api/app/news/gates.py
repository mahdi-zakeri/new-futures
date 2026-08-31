"""Optional news confirmation/block. Absent keys leave the strategy result unchanged."""

from __future__ import annotations

from typing import Any


def apply_news_gates(snap: dict[str, Any], cfg: dict[str, Any], res: dict[str, Any]) -> dict[str, Any]:
    reasons = res.setdefault("reasons", {})
    passed = list(reasons.get("passed") or [])
    failed = list(reasons.get("failed") or [])
    news = snap.get("news") or {}
    gated = False
    mode = str(cfg.get("news_mode") or "").upper()

    def _fail(msg: str) -> None:
        nonlocal gated
        gated = True
        failed.append(msg)

    def _pass(msg: str) -> None:
        nonlocal gated
        gated = True
        passed.append(msg)

    if cfg.get("min_news_impact") is not None:
        sc = news.get("impactScoreNow")
        ok = sc is not None and float(sc) >= float(cfg["min_news_impact"])
        (_pass if ok else _fail)(f"news impact {sc} >= {cfg['min_news_impact']}")
    if cfg.get("min_news_confidence") is not None:
        sc = news.get("confidenceScore")
        ok = sc is not None and float(sc) >= float(cfg["min_news_confidence"])
        (_pass if ok else _fail)(f"news confidence {sc} >= {cfg['min_news_confidence']}")
    if cfg.get("news_direction"):
        want = str(cfg["news_direction"]).upper()
        got = str(news.get("direction") or "").upper()
        (_pass if got == want else _fail)(f"news direction {got} == {want}")
    if cfg.get("news_event_type"):
        want = str(cfg["news_event_type"]).upper()
        got = str(news.get("eventType") or "").upper()
        (_pass if got == want else _fail)(f"news event {got} == {want}")
    if cfg.get("news_event_types"):
        allowed = {str(x).upper() for x in cfg["news_event_types"]}
        got = str(news.get("eventType") or "").upper()
        (_pass if got in allowed else _fail)(f"news event {got} in {sorted(allowed)}")
    if cfg.get("max_news_age_s") is not None:
        age = news.get("ageS")
        ok = age is not None and float(age) <= float(cfg["max_news_age_s"])
        (_pass if ok else _fail)(f"news age {age} <= {cfg['max_news_age_s']}")
    if cfg.get("min_news_sources") is not None:
        n = news.get("sourceCount") or 0
        ok = int(n) >= int(cfg["min_news_sources"])
        (_pass if ok else _fail)(f"news sources {n} >= {cfg['min_news_sources']}")
    if cfg.get("block_high_impact_bearish") or mode == "NEWS_BLOCKING":
        bad = str(news.get("direction") or "") == "BEARISH" and float(news.get("impactScoreNow") or 0) >= 70
        (_fail if bad else _pass)("block high-impact bearish news")
    if mode == "NEWS_REQUIRED":
        ok = str(news.get("signal") or "NO_SIGNAL") not in ("", "NO_SIGNAL")
        (_pass if ok else _fail)("news required")
    if mode == "NEWS_CONFIRMATION":
        ok = str(news.get("direction") or "") in ("BULLISH", "BEARISH") and float(news.get("impactScoreNow") or 0) >= 50
        (_pass if ok else _fail)("news confirmation")
    if mode == "NEWS_FILTER" and float(news.get("impactScoreNow") or 0) < 30:
        _pass("low-impact news ignored")
    if cfg.get("ignore_low_impact_news") and float(news.get("impactScoreNow") or 0) < 30:
        return res
    if not gated:
        return res
    reasons["passed"] = passed
    reasons["failed"] = failed
    if failed:
        res["pass"] = False
    return res
