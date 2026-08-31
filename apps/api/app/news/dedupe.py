"""Four-level deterministic dedupe + story clustering. No LLM."""

from __future__ import annotations

from typing import Any

from app.news.language import tokenize
from app.news.schema import CLUSTER_WINDOW_S, STORY_SIMILARITY, STORY_WINDOW_S, TITLE_SIMILARITY


def _jaccard(a: list[str], b: list[str]) -> float:
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def is_duplicate(article: dict[str, Any], known: list[dict[str, Any]]) -> dict[str, Any] | None:
    guid = str(article.get("guid") or "")
    canon = str(article.get("canonical_url") or "")
    ch = str(article.get("content_hash") or "")
    title_toks = tokenize(str(article.get("title") or ""))
    for row in known:
        if guid and row.get("guid") == guid:
            return row
        if canon and row.get("canonical_url") == canon:
            return row
        if ch and row.get("content_hash") == ch:
            return row
        if title_toks and _jaccard(title_toks, tokenize(str(row.get("title") or ""))) >= TITLE_SIMILARITY:
            return row
    return None


def cluster_key(article: dict[str, Any], window_s: float = CLUSTER_WINDOW_S) -> str:
    assets = article.get("assets") or []
    asset = (assets[0] if assets else "MARKET")
    if isinstance(asset, str):
        asset = asset.upper()
    et = article.get("eventType") or article.get("event_type") or "OTHER"
    ts = float(article.get("publishedTs") or article.get("published_at") or 0)
    bucket = int(ts // window_s) if ts else 0
    return f"{asset}|{et}|{bucket}"


def confirmation(source_count: int, qualities: list[str]) -> str:
    primary = sum(1 for q in qualities if q in ("PRIMARY_SOURCE", "HIGH_QUALITY_MEDIA"))
    if source_count >= 3 and primary >= 1:
        return "HIGH"
    if source_count >= 2:
        return "MEDIUM"
    return "LOW"


def confirmation_score(n_independent: int, qualities: list[str]) -> float:
    """0-100. Syndicated copies of the same hash should already be collapsed before this."""
    primary = sum(1 for q in qualities if q in ("PRIMARY_SOURCE", "HIGH_QUALITY_MEDIA"))
    if n_independent <= 0:
        return 20.0
    if n_independent == 1:
        return 55.0 if primary else 45.0
    if n_independent == 2:
        return 75.0 if primary else 68.0
    return min(95.0, 82.0 + 4.0 * min(primary, 3))


def _mode(xs: list[Any]) -> Any:
    if not xs:
        return None
    counts: dict[str, int] = {}
    for x in xs:
        counts[str(x)] = counts.get(str(x), 0) + 1
    return max(counts, key=counts.get)  # type: ignore[arg-type]


def _max_impact(xs: list[Any]) -> str:
    order = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
    best = "LOW"
    for x in xs:
        if order.get(str(x).upper(), 0) > order.get(best, 0):
            best = str(x).upper()
    return best


def cluster_articles(articles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for a in articles:
        groups.setdefault(cluster_key(a), []).append(a)
    events: list[dict[str, Any]] = []
    for key, rows in groups.items():
        asset, et, _ = key.split("|", 2)
        hashes = {r.get("content_hash") or r.get("id") for r in rows}
        sources = {r.get("source_id") or r.get("source") for r in rows if r.get("source_id") or r.get("source")}
        n = max(len(sources), len(hashes), 1)
        qualities = [str(r.get("sourceQuality") or "UNKNOWN") for r in rows]
        conf = confirmation(n, qualities)
        directions = [r.get("direction") for r in rows if r.get("direction")]
        impacts = [r.get("impact") for r in rows if r.get("impact")]
        published = max(float(r.get("publishedTs") or r.get("published_at") or 0) for r in rows)
        discovered = max(float(r.get("discovered_at") or r.get("retrievedAt") or published) for r in rows)
        assets = [asset] if asset != "MARKET" else list({x for r in rows for x in (r.get("assets") or [])})
        events.append(
            {
                "id": f"evt_{key}",
                "key": key,
                "storyId": f"story_{key}",
                "assets": assets,
                "eventType": et,
                "direction": _mode(directions) or "NEUTRAL",
                "impact": _max_impact(impacts),
                "confirmation": conf,
                "confirmationScore": confirmation_score(n, qualities),
                "sourceCount": n,
                "articleIds": [r.get("id") for r in rows],
                "publishedTs": published,
                "publishedAt": published,
                "discovered_at": discovered,
                "asOfTs": discovered,
                "title": rows[0].get("title"),
                "summary": next((r.get("summary") for r in rows if r.get("summary")), rows[0].get("title")),
            }
        )
    return events


def assign_stories(articles: list[dict[str, Any]], window_s: float = STORY_WINDOW_S) -> list[dict[str, Any]]:
    """Group near-duplicate reporting of the same event across publishers."""
    stories: list[dict[str, Any]] = []
    for art in sorted(articles, key=lambda a: float(a.get("publishedTs") or 0)):
        toks = tokenize(str(art.get("title") or ""))
        ts = float(art.get("publishedTs") or 0)
        primary = (art.get("assets") or ["MARKET"])
        primary = primary[0] if primary else "MARKET"
        matched = None
        for st in stories:
            if abs(float(st["publishedTs"]) - ts) > window_s:
                continue
            if st.get("primary") not in (primary, "MARKET") and primary not in (st.get("primary"), "MARKET"):
                continue
            if _jaccard(toks, st["tokens"]) >= STORY_SIMILARITY:
                matched = st
                break
        if matched is None:
            sid = f"story_{art.get('id')}"
            matched = {
                "id": sid,
                "tokens": toks,
                "primary": primary,
                "publishedTs": ts,
                "articleIds": [],
                "sources": set(),
            }
            stories.append(matched)
        matched["articleIds"].append(art.get("id"))
        matched["sources"].add(art.get("source_id") or art.get("source"))
        art["storyId"] = matched["id"]
        if toks and len(toks) > len(matched["tokens"]):
            matched["tokens"] = toks
    out = []
    for st in stories:
        out.append(
            {
                "id": st["id"],
                "articleIds": st["articleIds"],
                "sourceCount": len(st["sources"]),
                "primaryAsset": st["primary"],
                "publishedTs": st["publishedTs"],
            }
        )
    return out
