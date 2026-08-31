"""RSS 2.0 / Atom parse + HTTP fetch. One broken source must not stop the pipeline."""

from __future__ import annotations

import ipaddress
import logging
import socket
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import urlparse

from app.news.schema import FETCH_TIMEOUT_S, MAX_FEED_BYTES, MAX_ITEMS_PER_FEED

log = logging.getLogger("ourbit.news.fetch")

ATOM = "{http://www.w3.org/2005/Atom}"
RDF = "{http://purl.org/rss/1.0/}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}"
DC = "{http://purl.org/dc/elements/1.1/}"
_BLOCKED_HOSTS = frozenset({"localhost", "metadata.google.internal"})


def _text(el: ET.Element | None) -> str:
    if el is None:
        return ""
    if el.text and el.text.strip():
        return el.text.strip()
    parts = [t.strip() for t in el.itertext() if t and t.strip()]
    return " ".join(parts)[:8000]


def _child(el: ET.Element, *names: str) -> ET.Element | None:
    for name in names:
        found = el.find(name)
        if found is not None:
            return found
    return None


def url_allowed(url: str) -> bool:
    """Reject non-http(s) and obviously private/loopback targets (SSRF)."""
    try:
        p = urlparse(url)
    except Exception:
        return False
    if p.scheme not in ("http", "https"):
        return False
    host = (p.hostname or "").lower()
    if not host or host in _BLOCKED_HOSTS or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved)
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return True  # allow DNS-fail at fetch time rather than blocking unknown public hosts
    for info in infos:
        addr = info[4][0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return False
    return True


def parse_feed(xml: str, source_url: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not xml or not xml.strip():
        return rows
    try:
        root = ET.fromstring(xml.strip())
    except ET.ParseError:
        try:
            root = ET.fromstring(xml.encode("utf-8", "ignore").decode("utf-8", "ignore"))
        except ET.ParseError:
            return rows
    items = (
        root.findall(".//item")
        or root.findall(f".//{ATOM}entry")
        or root.findall(f".//{RDF}item")
        or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    )
    for it in items[:MAX_ITEMS_PER_FEED]:
        title = _text(_child(it, "title", f"{ATOM}title"))
        link_el = _child(it, "link", f"{ATOM}link")
        url = _text(link_el)
        if not url and link_el is not None:
            url = link_el.get("href") or ""
        if not url:
            url = _text(_child(it, f"{ATOM}id", "guid", "id"))
        guid = _text(_child(it, "guid", f"{ATOM}id", "id")) or url
        pub = _text(
            _child(
                it,
                "pubDate",
                f"{ATOM}published",
                f"{ATOM}updated",
                f"{DC}date",
                "published",
                "updated",
            )
        )
        desc = _text(_child(it, "description", f"{ATOM}summary", f"{ATOM}content", f"{CONTENT}encoded", "summary"))
        content = _text(_child(it, f"{CONTENT}encoded", f"{ATOM}content", "content:encoded", "content")) or desc
        author = _text(_child(it, "author", f"{ATOM}author", f"{DC}creator", "dc:creator"))
        if not author:
            name_el = it.find(f"{ATOM}author/{ATOM}name")
            author = _text(name_el)
        img = ""
        enc = it.find("enclosure")
        if enc is not None and str(enc.get("type") or "").startswith("image"):
            img = enc.get("url") or ""
        if not img:
            media = it.find("{http://search.yahoo.com/mrss/}content")
            if media is not None:
                img = media.get("url") or ""
        if not title:
            continue
        if not url:
            url = guid or source_url
        rows.append(
            {
                "guid": guid[:800],
                "title": title[:500],
                "url": url[:800],
                "description": desc[:2000],
                "content": content[:8000],
                "author": author[:200],
                "published_raw": pub[:80],
                "image_url": img[:800],
                "source_url": source_url,
            }
        )
    return rows


async def fetch_source(src: dict[str, Any], *, timeout: float = FETCH_TIMEOUT_S) -> dict[str, Any]:
    """Return {ok, status, items, etag, last_modified, error, not_modified}."""
    url = str(src.get("url") or "")
    out: dict[str, Any] = {"ok": False, "status": None, "items": [], "error": None, "not_modified": False}
    if not url_allowed(url):
        out["error"] = "url_rejected"
        return out
    try:
        import httpx
    except Exception as exc:  # pragma: no cover
        out["error"] = type(exc).__name__
        return out
    try:
        from app.online.exceptions import OnlineDeniedError
        from app.online.gate import authorize, note_response

        decision = authorize()
    except OnlineDeniedError as exc:
        out["error"] = f"online_denied:{exc.code}"
        return out
    headers = {"User-Agent": "OurbitIntelNews/1.0", "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"}
    if src.get("etag"):
        headers["If-None-Match"] = str(src["etag"])
    if src.get("last_modified"):
        headers["If-Modified-Since"] = str(src["last_modified"])
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, max_redirects=3) as client:
            r = await client.get(url, headers=headers)
        note_response(decision, len(r.content or b""))
    except Exception as exc:
        out["error"] = type(exc).__name__
        log.info("rss fetch fail source=%s err=%s", src.get("source_id"), type(exc).__name__)
        return out
    out["status"] = r.status_code
    if r.status_code == 304:
        out["ok"] = True
        out["not_modified"] = True
        return out
    if r.status_code >= 400:
        out["error"] = f"http_{r.status_code}"
        return out
    loc = str(r.url)
    if loc != url and not url_allowed(loc):
        out["error"] = "redirect_rejected"
        return out
    raw = r.content[: MAX_FEED_BYTES + 1]
    if len(raw) > MAX_FEED_BYTES:
        out["error"] = "body_too_large"
        return out
    text = r.text
    if not text:
        try:
            text = raw.decode(r.encoding or "utf-8", "replace")
        except Exception:
            text = raw.decode("utf-8", "replace")
    out["items"] = parse_feed(text, url)
    out["ok"] = True
    out["etag"] = r.headers.get("ETag")
    out["last_modified"] = r.headers.get("Last-Modified")
    return out
