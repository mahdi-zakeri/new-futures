"""Rule-based news intelligence. No LLM. No look-ahead. No order execution."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient

from app.ai.news import parse_rss
from app.main import app
from app.news.analyzer import LLMNewsAnalyzer, RuleBasedNewsAnalyzer
from app.news.dedupe import assign_stories, is_duplicate
from app.news.engine import process_articles
from app.news.entities import extract_entities
from app.news.events import classify_event
from app.news.fetch import parse_feed, url_allowed
from app.news.gates import apply_news_gates
from app.news.impact import decay_value, impact_score
from app.news.normalize import canonical_url, parse_published
from app.news.sentiment import sentiment_of
from app.news.signals import news_as_of, to_news_signal
from app.news.sources import new_source
from app.storage.memory import STORE
from app.trading.backtest import run_backtest
from app.analytics.engine import Klines


RSS = """<?xml version="1.0"?>
<rss version="2.0"><channel>
<title>Feed</title>
<item>
  <title>Bitcoin ETF sees record inflows</title>
  <link>https://example.com/a</link>
  <guid>g1</guid>
  <pubDate>Tue, 21 Jan 2025 12:00:00 GMT</pubDate>
  <description>Spot bitcoin ETFs attract inflows.</description>
</item>
<item>
  <title>Exchange hack drains hot wallet</title>
  <link>https://example.com/b</link>
  <guid>g2</guid>
  <description>Funds stolen after a breach.</description>
</item>
</channel></rss>
"""

ATOM = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Atom</title>
  <entry>
    <title>Solana listing on Ourbit</title>
    <id>atom-1</id>
    <updated>2025-01-21T15:00:00Z</updated>
    <link href="https://example.com/sol"/>
    <summary>Will list SOL perpetuals.</summary>
  </entry>
</feed>
"""


def _reset():
    STORE.ai_news_articles.clear()
    STORE.ai_news_signals.clear()
    STORE.ai_news_events.clear()
    STORE.news_stories.clear()
    STORE.news_reactions.clear()
    STORE.alerts.clear()
    STORE.notifications.clear()


def test_parse_rss_and_atom_and_bad_xml():
    rss = parse_feed(RSS, "https://example.com/rss")
    assert len(rss) == 2
    assert rss[0]["title"].startswith("Bitcoin ETF")
    atom = parse_feed(ATOM, "https://example.com/atom")
    assert atom[0]["title"].startswith("Solana")
    assert parse_rss("<not-xml", "x") == []
    assert parse_feed("", "x") == []


def test_timestamps_are_utc_and_distinct_from_discovery():
    ts = parse_published("Tue, 21 Jan 2025 12:00:00 GMT", 0)
    assert ts == 1737460800.0
    src = new_source(source_id="t", url="https://example.com/rss", enabled=True)
    from app.news.normalize import normalize_item

    now = 1_800_000_000.0
    art = normalize_item(parse_feed(RSS, "https://example.com/rss")[0], src, now=now)
    assert art["published_at"] < art["discovered_at"]
    assert art["discovered_at"] == now


def test_canonical_url_and_ssrf():
    assert canonical_url("https://WWW.Example.com/a/?utm=1") == "https://example.com/a"
    assert url_allowed("http://127.0.0.1/rss") is False
    assert url_allowed("file:///etc/passwd") is False
    assert url_allowed("https://example.com/rss") is True


def test_dedupe_four_levels_and_story_cluster():
    _reset()
    src = new_source(source_id="a", url="https://a.example/rss", name="A", trust_score=80)
    now = 1_700_000_000.0
    a = {
        "guid": "g",
        "title": "Bitcoin ETF sees record inflows",
        "url": "https://a.example/story",
        "description": "inflows",
        "content": "",
        "author": "",
        "published_raw": "",
        "image_url": "",
    }
    process_articles(STORE, [a], src, now=now)
    n = len(STORE.ai_news_articles)
    process_articles(STORE, [{**a, "guid": "g"}], src, now=now)
    assert len(STORE.ai_news_articles) == n
    b = {**a, "guid": "other", "url": "https://b.example/copy", "title": "Bitcoin ETFs attract major institutional inflows"}
    src2 = new_source(source_id="b", url="https://b.example/rss", name="B", trust_score=80)
    process_articles(STORE, [b], src2, now=now)
    stories = assign_stories(list(STORE.ai_news_articles))
    assert stories
    known = list(STORE.ai_news_articles)
    assert is_duplicate({"guid": "no", "canonical_url": "https://a.example/story", "title": "x", "content_hash": "z"}, known)


def test_entity_extraction_avoids_short_false_positives():
    ents = extract_entities("Bitcoin and Ethereum rally as SEC reviews spot ETF")
    ids = {e["id"] for e in ents}
    assert "BTC_USDT" in ids
    assert "ETH_USDT" in ids
    assert "SEC" in ids
    noise = extract_entities("One can invest in real estate in IN")
    assert not any(e["id"].endswith("_USDT") and e["alias"] in ("in", "one") for e in noise)


def test_event_classification_uses_negatives():
    assert classify_event("Binance will list SOL")["eventType"] == "LISTING"
    assert classify_event("Exchange will delist token")["eventType"] == "DELISTING"
    assert classify_event("Hot wallet hack drains funds")["eventType"] == "HACK"
    assert classify_event("This is not a hack, just a rumor")["eventType"] != "HACK"
    assert classify_event("Bitcoin ETF inflows hit records")["eventType"] in ("ETF_FLOW", "ETF")


def test_sentiment_is_not_trade_direction():
    s = sentiment_of("Exchange suffers $500M hack")
    assert s["direction"] == "BEARISH"
    ents = extract_entities("Binance suffers $500M hack")
    assert any(e["type"] == "EXCHANGE" for e in ents)


def test_impact_confidence_decay_and_signal():
    _reset()
    src = new_source(source_id="major", url="https://news.example/rss", name="Major", trust_score=90, trust_tier="major_news")
    now = 1_700_000_000.0
    process_articles(
        STORE,
        [
            {
                "guid": "h1",
                "title": "Major exchange hack drains hot wallet",
                "url": "https://news.example/hack",
                "description": "stolen funds after exploit",
                "content": "",
                "author": "",
                "published_raw": "",
                "image_url": "",
            }
        ],
        src,
        now=now,
    )
    art = STORE.ai_news_articles[-1]
    assert art["eventType"] == "HACK"
    assert art["impactScore"] > 70
    assert art["direction"] == "BEARISH"
    later = decay_value(art["impactScore"], now, "HACK", now=now + 24 * 3600)
    assert later < art["impactScore"]
    sigs = STORE.ai_news_signals
    assert sigs
    assert sigs[0]["signal"] == "RISK_WARNING"
    assert sigs[0]["executesTrade"] is False
    assert any(a.get("type") in ("SECURITY_INCIDENT", "HIGH_IMPACT_NEWS") for a in STORE.alerts)


def test_confirmation_rises_with_independent_sources():
    from app.news.dedupe import confirmation_score

    assert confirmation_score(1, ["UNKNOWN"]) < confirmation_score(2, ["HIGH_QUALITY_MEDIA", "PRIMARY_SOURCE"])
    assert confirmation_score(3, ["PRIMARY_SOURCE", "HIGH_QUALITY_MEDIA", "SECONDARY_MEDIA"]) >= 90


def test_no_lookahead_discovered_at():
    T = 1_700_000_000.0
    rows = [
        {"id": "old", "discovered_at": T - 10, "publishedAt": T + 999},
        {"id": "future", "discovered_at": T + 10, "publishedAt": T - 999},
    ]
    seen = news_as_of(rows, T)
    assert [r["id"] for r in seen] == ["old"]


def test_news_gates_do_not_trade():
    snap = {
        "news": {
            "signal": "RISK_WARNING",
            "impactScoreNow": 90,
            "direction": "BEARISH",
            "confidenceScore": 80,
            "eventType": "HACK",
            "sourceCount": 2,
            "ageS": 60,
        }
    }
    res = {"pass": True, "reasons": {"passed": [], "failed": []}}
    out = apply_news_gates(snap, {"block_high_impact_bearish": True}, res)
    assert out["pass"] is False
    untouched = apply_news_gates(snap, {}, {"pass": True, "reasons": {"passed": [], "failed": []}})
    assert untouched["pass"] is True


def test_rule_analyzer_interface_llm_stub():
    a = RuleBasedNewsAnalyzer().analyze({"title": "BTC ETF approval", "description": "", "trust_score": 80})
    assert a["eventType"] in ("ETF", "ETF_FLOW")
    assert a["analyzer"] == "rules"
    llm = LLMNewsAnalyzer()
    try:
        llm.analyze({"title": "x"})
        raise AssertionError("llm should not run in MVP")
    except RuntimeError:
        pass


def test_backtest_news_flag_and_api(monkeypatch):
    _reset()
    kl = Klines(
        interval="Min15",
        time=[1_700_000_000_000 + i * 900_000 for i in range(60)],
        open=[100.0] * 60,
        high=[101.0] * 60,
        low=[99.0] * 60,
        close=[100.0] * 60,
        vol=[1.0] * 60,
        amount=[1.0] * 60,
    )
    off = run_backtest(symbol="AAA_USDT", kl=kl, strategy_id="momentum_breakout_long", news_enabled=False, warmup=50)
    on = run_backtest(symbol="AAA_USDT", kl=kl, strategy_id="momentum_breakout_long", news_enabled=True, warmup=50)
    assert "trades" in off and "trades" in on
    with TestClient(app) as client:
        assert client.get("/api/v1/news/sources").status_code == 200
        assert client.get("/api/v1/news").status_code == 200
        assert client.get("/api/v1/news/signals").status_code == 200
        assert client.get("/api/v1/news/markers").status_code == 200


def test_impact_scores_are_ordered():
    hack = impact_score(event_type="HACK", trust_score=90, severity=0.95, entity_importance=0.75)
    partner = impact_score(event_type="PARTNERSHIP", trust_score=60, severity=0.4, entity_importance=0.4)
    other = impact_score(event_type="OTHER", trust_score=40, severity=0.15, entity_importance=0.35)
    assert hack > partner > other
