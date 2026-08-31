"""RSS → normalize → dedupe → rules → impact → signals → alerts. No LLM, no orders."""

from __future__ import annotations

import logging
import time
from typing import Any

from app.news.alerts import alerts_from_signals
from app.news.analyzer import NewsAnalyzer, RuleBasedNewsAnalyzer
from app.news.dedupe import assign_stories, cluster_articles, is_duplicate
from app.news.fetch import fetch_source
from app.news.normalize import normalize_item
from app.news.reactions import reaction_for_event
from app.news.signals import to_news_signal
from app.news.sources import mark_failure, mark_success, seed_sources, source_due

log = logging.getLogger("ourbit.news")

NEWS_DETECTED = "NEWS_DETECTED"


def _metrics(store: Any) -> dict[str, Any]:
    defaults = {
        "rss_fetch_success": 0,
        "rss_fetch_failure": 0,
        "articles_ingested": 0,
        "articles_deduplicated": 0,
        "articles_processed": 0,
        "events_detected": 0,
        "signals_generated": 0,
    }
    m = getattr(store, "news_metrics", None)
    if not isinstance(m, dict):
        m = dict(defaults)
        store.news_metrics = m
        return m
    for k, v in defaults.items():
        m.setdefault(k, v)
    return m


def ensure_sources(store: Any, rss_urls: list[str] | None = None) -> dict[str, dict[str, Any]]:
    src = getattr(store, "news_sources", None) or {}
    src = seed_sources(src, rss_urls)
    store.news_sources = src
    return src


def known_symbols(store: Any) -> list[str]:
    return [str(s) for s in (getattr(store, "tickers", {}) or {}).keys()][:400]


def _publish(store: Any, payload: dict[str, Any]) -> None:
    notes = getattr(store, "notifications", None)
    if notes is None:
        return
    notes.insert(0, payload)
    del notes[200:]


def rebuild_events(store: Any, *, now: float | None = None) -> list[dict[str, Any]]:
    arts = [a for a in (store.ai_news_articles or []) if a.get("eventType")]
    stories = assign_stories(arts)
    store.news_stories = stories[-400:]
    events = cluster_articles(arts)
    by_art = {a.get("id"): a for a in arts}
    for ev in events:
        ids = ev.get("articleIds") or []
        scores = [float((by_art.get(i) or {}).get("impactScore") or 0) for i in ids]
        ev["impactScore"] = max(scores) if scores else 0.0
        ev["marketWide"] = any(bool((by_art.get(i) or {}).get("marketWide")) for i in ids)
        if ids:
            ev["storyId"] = (by_art.get(ids[0]) or {}).get("storyId") or ev.get("storyId")
    store.ai_news_events = events[-300:]
    store.news_events = store.ai_news_events
    signals = [to_news_signal(e, now=now) for e in events]
    by_id = {s["id"]: s for s in signals}
    store.ai_news_signals = list(by_id.values())[-300:]
    store.news_signals = store.ai_news_signals
    return store.ai_news_signals


def process_articles(
    store: Any,
    rows: list[dict[str, Any]],
    src: dict[str, Any] | None = None,
    *,
    analyzer: NewsAnalyzer | None = None,
    now: float | None = None,
) -> list[dict[str, Any]]:
    analyzer = analyzer or RuleBasedNewsAnalyzer()
    now = now if now is not None else time.time()
    src = src or {"source_id": "manual", "name": "manual", "trust_score": 50, "language": "en", "category": "CRYPTO_NEWS"}
    m = _metrics(store)
    known = known_symbols(store)
    fresh: list[dict[str, Any]] = []
    existing = list(store.ai_news_articles)
    for raw in rows:
        art = normalize_item(raw, src, now=now) if "published_raw" in raw or "guid" in raw else dict(raw)
        if "id" not in art:
            art = normalize_item(
                {
                    "title": art.get("title"),
                    "url": art.get("url"),
                    "guid": art.get("guid") or art.get("hash") or art.get("id"),
                    "description": art.get("excerpt") or art.get("description") or "",
                    "content": art.get("content") or "",
                    "author": art.get("author") or "",
                    "published_raw": "",
                    "image_url": "",
                },
                src,
                now=now,
            )
            if raw.get("publishedTs"):
                art["published_at"] = art["publishedTs"] = art["publishedAt"] = float(raw["publishedTs"])
            if raw.get("id"):
                art["id"] = raw["id"]
                art["hash"] = raw.get("hash") or raw["id"]
        dup = is_duplicate(art, existing + fresh)
        if dup:
            m["articles_deduplicated"] = int(m["articles_deduplicated"]) + 1
            art["duplicateOf"] = dup.get("id")
            continue
        classified = analyzer.analyze(art, known_symbols=known)
        art.update(classified)
        art["processed_at"] = now
        art.setdefault("discovered_at", float(art.get("retrievedAt") or now))
        art.setdefault("publishedTs", float(art.get("published_at") or art.get("publishedAt") or now))
        art.setdefault("publishedAt", art["publishedTs"])
        fresh.append(art)
        existing.append(art)
    if not fresh:
        return rebuild_events(store, now=now)
    store.ai_news_articles.extend(fresh)
    del store.ai_news_articles[:-2000]
    store.news_articles = store.ai_news_articles
    m["articles_ingested"] = int(m["articles_ingested"]) + len(fresh)
    m["articles_processed"] = int(m["articles_processed"]) + len(fresh)
    signals = rebuild_events(store, now=now)
    m["events_detected"] = len(store.ai_news_events)
    m["signals_generated"] = len(signals)
    new_alerts = alerts_from_signals(signals[-40:], now=now)
    if new_alerts:
        store.alerts = (new_alerts + list(store.alerts))[:500]
        store.notifications.insert(0, {"ts": now, "type": NEWS_DETECTED, "message": new_alerts[0]["message"]})
        del store.notifications[200:]
    for art in fresh:
        if float(art.get("impactScore") or 0) < 55:
            continue
        _publish(
            store,
            {
                "ts": now,
                "type": NEWS_DETECTED,
                "message": art.get("title"),
                "payload": {
                    "news_id": art.get("id"),
                    "event_type": art.get("eventType"),
                    "symbols": art.get("assets") or [],
                    "impact": art.get("impactScore"),
                    "confidence": art.get("trust_score"),
                    "direction": art.get("direction"),
                    "timestamp": art.get("discovered_at"),
                    "executesTrade": False,
                },
            },
        )
    return signals


async def poll_sources(
    store: Any,
    *,
    rss_urls: list[str] | None = None,
    analyzer: NewsAnalyzer | None = None,
    force: bool = False,
) -> dict[str, Any]:
    t0 = time.time()
    srcs = ensure_sources(store, rss_urls)
    m = _metrics(store)
    analyzer = analyzer or RuleBasedNewsAnalyzer()
    fetched = 0
    failed = 0
    for src in sorted(srcs.values(), key=lambda s: int(s.get("priority") or 50)):
        if not force and not source_due(src):
            continue
        result = await fetch_source(src)
        if result.get("not_modified"):
            mark_success(src)
            fetched += 1
            m["rss_fetch_success"] = int(m["rss_fetch_success"]) + 1
            continue
        if not result.get("ok"):
            mark_failure(src, str(result.get("error") or "fetch_failed"), result.get("status"))
            failed += 1
            m["rss_fetch_failure"] = int(m["rss_fetch_failure"]) + 1
            continue
        mark_success(src, etag=result.get("etag"), last_modified=result.get("last_modified"), n=len(result.get("items") or []))
        fetched += 1
        m["rss_fetch_success"] = int(m["rss_fetch_success"]) + 1
        try:
            process_articles(store, result.get("items") or [], src, analyzer=analyzer)
        except Exception:
            log.exception("news process failed source=%s", src.get("source_id"))
    refresh_reactions(store)
    m["last_poll_s"] = round(time.time() - t0, 3)
    m["rss_sources_total"] = len(srcs)
    m["rss_sources_healthy"] = sum(1 for s in srcs.values() if s.get("enabled") and not s.get("last_error"))
    m["cycle_success"] = fetched
    m["cycle_failure"] = failed
    return m


def refresh_reactions(store: Any) -> None:
    from app.analytics.engine import Klines

    kmap: dict[str, Any] = {}
    for sym, ivs in (getattr(store, "klines", None) or {}).items():
        payload = (ivs or {}).get("Min15") or (ivs or {}).get("Min5") or (ivs or {}).get("Min60")
        if not payload:
            continue
        try:
            kmap[str(sym)] = payload if isinstance(payload, Klines) else Klines.from_api("Min15", payload)
        except Exception:
            continue
    reactions = list(getattr(store, "news_reactions", None) or [])
    known = {r.get("eventId") for r in reactions}
    for ev in list(store.ai_news_events or [])[-80:]:
        if ev.get("id") in known:
            continue
        if float(ev.get("impactScore") or 0) < 50 and str(ev.get("impact") or "") != "HIGH":
            continue
        row = reaction_for_event(ev, kmap)
        if row:
            reactions.append(row)
    store.news_reactions = reactions[-400:]
