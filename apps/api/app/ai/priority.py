"""Deterministic coin ranking. No LLM. Top-K only — never scan the full universe with AI."""

from __future__ import annotations

from typing import Any

W_VOL = 1.2
W_MOVE = 1.0
W_OI = 0.4
W_FUND = 0.6
W_NEWS = 1.4
W_SIGNAL = 1.5
W_ALERT = 0.8


def priority_score(
    row: dict[str, Any],
    *,
    has_signal: bool = False,
    news_n: int = 0,
    alert_n: int = 0,
) -> float:
    flags = row.get("flags") or {}
    scores = row.get("scores") or {}
    chg = abs(float(row.get("change24h") or row.get("riseFallRate") or 0))
    if chg > 2:
        chg = chg / 100.0
    vol = 1.0 if flags.get("unusualVol") else float(scores.get("volume") or 0) / 100.0
    oi = float(scores.get("openInterest") or scores.get("oi") or 0) / 100.0
    fund = 1.0 if flags.get("fundingExtreme") else float(scores.get("funding") or 0) / 100.0
    move = 1.0 if flags.get("priceAccelerating") else min(1.0, chg * 8)
    return (
        W_VOL * vol
        + W_MOVE * move
        + W_OI * oi
        + W_FUND * fund
        + W_NEWS * min(3, news_n)
        + W_SIGNAL * (1.0 if has_signal else 0.0)
        + W_ALERT * min(3, alert_n)
    )


def top_symbols(
    intel: list[dict[str, Any]],
    *,
    signals: list[dict[str, Any]] | None = None,
    news: list[dict[str, Any]] | None = None,
    alerts: list[dict[str, Any]] | None = None,
    k: int = 20,
) -> list[tuple[str, float]]:
    live = {s.get("symbol") for s in (signals or []) if s.get("status") in {"CREATED", "CANDIDATE", "WAITING_ENTRY", "ACTIVE"}}
    news_c: dict[str, int] = {}
    for n in news or []:
        for a in n.get("assets") or [n.get("symbol")]:
            if a:
                news_c[str(a)] = news_c.get(str(a), 0) + 1
    alert_c: dict[str, int] = {}
    for a in alerts or []:
        s = a.get("symbol")
        if s:
            alert_c[str(s)] = alert_c.get(str(s), 0) + 1
    ranked: list[tuple[str, float]] = []
    for row in intel:
        sym = row.get("symbol")
        if not sym:
            continue
        ranked.append(
            (
                str(sym),
                priority_score(
                    row,
                    has_signal=sym in live,
                    news_n=news_c.get(str(sym), 0),
                    alert_n=alert_c.get(str(sym), 0),
                ),
            )
        )
    ranked.sort(key=lambda x: -x[1])
    return ranked[:k]
