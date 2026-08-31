"""Deterministic stamps. The LLM never sets signal status."""

from __future__ import annotations

from typing import Any


def decide(
    *,
    rule_pass: bool,
    direction: str,
    ai_bias: str | None,
    ai_confidence: float,
    news_direction: str | None,
    news_impact: str | None,
    news_confidence: float,
    error: str | None,
) -> dict[str, Any]:
    """CONFIRM / CONFLICT / WARN / NEWS_ALERT. Scores stay on separate axes."""
    d = (direction or "").upper()
    bias = (ai_bias or "NEUTRAL").upper()
    nd = (news_direction or "NEUTRAL").upper()
    ni = (news_impact or "LOW").upper()
    news_high_bear = ni == "HIGH" and nd == "BEARISH"
    news_high_bull = ni == "HIGH" and nd == "BULLISH"
    against = (d == "LONG" and bias == "BEARISH") or (d == "SHORT" and bias == "BULLISH")
    with_ = (d == "LONG" and bias == "BULLISH") or (d == "SHORT" and bias == "BEARISH")
    news_against = (d == "LONG" and news_high_bear) or (d == "SHORT" and news_high_bull)

    if not rule_pass:
        stamp = "NEWS_ALERT" if ni == "HIGH" else "WATCH"
        mctx = "ADVERSE" if ni == "HIGH" else "NEUTRAL"
        return _out(stamp, ai_confidence, news_confidence, mctx, "fail")

    if error:
        return _out("AI_UNCONFIRMED", 0.0, news_confidence, "NEUTRAL", error)

    if with_ and not news_against:
        return _out("CONFIRMED", ai_confidence, news_confidence, "FAVORABLE", "align")

    if (against and ai_confidence >= 0.65) or (against and news_against):
        return _out("CONFLICT", ai_confidence, news_confidence, "ADVERSE", "contradict")

    if news_against:
        return _out("CONFLICT", ai_confidence, news_confidence, "ADVERSE", "news-against")

    if against:
        return _out("WATCH", ai_confidence, news_confidence, "ADVERSE", "weaken")

    return _out("WATCH", ai_confidence, news_confidence, "NEUTRAL", "neutral")


def _out(status: str, ai_c: float, news_c: float, mctx: str, reason: str) -> dict[str, Any]:
    return {
        "status": status,
        "aiConfidence": round(float(ai_c or 0), 4),
        "newsConfidence": round(float(news_c or 0), 4),
        "marketContext": mctx,
        "reason": reason,
    }
