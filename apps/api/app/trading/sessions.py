"""IANA-timezone financial sessions with DST. All comparisons in UTC."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, time, timezone
from zoneinfo import ZoneInfo

ASIA = ZoneInfo("Asia/Tokyo")
LONDON = ZoneInfo("Europe/London")
NEW_YORK = ZoneInfo("America/New_York")

SESSION_WINDOWS: dict[str, tuple[ZoneInfo, time, time]] = {
    "ASIA": (ASIA, time(9, 0), time(18, 0)),
    "LONDON": (LONDON, time(8, 0), time(16, 30)),
    "NEW_YORK": (NEW_YORK, time(9, 30), time(16, 0)),
}

OVERLAP_PAIRS: dict[str, tuple[str, str]] = {
    "ASIA_LONDON": ("ASIA", "LONDON"),
    "LONDON_NEW_YORK": ("LONDON", "NEW_YORK"),
}

SESSION_ORDER = ("ASIA", "LONDON", "NEW_YORK", "ASIA_LONDON", "LONDON_NEW_YORK")


@dataclass(frozen=True)
class SessionState:
    now_utc: datetime
    active: tuple[str, ...]
    overlap: str | None
    next_session: str
    seconds_to_next: int
    overlaps: tuple[str, ...] = ()


def _in_window(now_utc: datetime, tz: ZoneInfo, start: time, end: time) -> bool:
    local = now_utc.astimezone(tz).time()
    if start <= end:
        return start <= local < end
    return local >= start or local < end


def active_sessions(now: datetime | None = None) -> list[str]:
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    found: list[str] = []
    for name, (tz, start, end) in SESSION_WINDOWS.items():
        if _in_window(now_utc, tz, start, end):
            found.append(name)
    for tag, (a, b) in OVERLAP_PAIRS.items():
        if a in found and b in found:
            found.append(tag)
    return found


def overlap_name(active: list[str]) -> str | None:
    if "LONDON_NEW_YORK" in active:
        return "LONDON_NEW_YORK"
    if "ASIA_LONDON" in active:
        return "ASIA_LONDON"
    return None


def next_open(now: datetime | None = None) -> tuple[str, int]:
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    best: tuple[str, int] | None = None
    for name, (tz, start, _end) in SESSION_WINDOWS.items():
        local = now_utc.astimezone(tz)
        candidate = local.replace(hour=start.hour, minute=start.minute, second=0, microsecond=0)
        if candidate <= local:
            candidate = candidate + timedelta(days=1)
        delta = int((candidate.astimezone(timezone.utc) - now_utc).total_seconds())
        if best is None or delta < best[1]:
            best = (name, max(delta, 0))
    return best or ("ASIA", 0)


def session_state(now: datetime | None = None) -> SessionState:
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    active = tuple(active_sessions(now_utc))
    nxt, secs = next_open(now_utc)
    ovs = tuple(x for x in active if x in OVERLAP_PAIRS)
    return SessionState(now_utc, active, overlap_name(list(active)), nxt, secs, ovs)


def session_for_ts(ts_ms: int) -> list[str]:
    return active_sessions(datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc))


def allowed(strategy_sessions: list[str], now: datetime | None = None) -> bool:
    if not strategy_sessions:
        return True
    cur = set(active_sessions(now))
    return bool(cur.intersection(strategy_sessions))


def _daily_windows(name: str, now_utc: datetime, days: int = 3) -> list[tuple[datetime, datetime]]:
    tz, start, end = SESSION_WINDOWS[name]
    local = now_utc.astimezone(tz)
    out: list[tuple[datetime, datetime]] = []
    for d in range(-1, days):
        base = local + timedelta(days=d)
        s = base.replace(hour=start.hour, minute=start.minute, second=0, microsecond=0)
        e = base.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0)
        if e <= s:
            e = e + timedelta(days=1)
        out.append((s.astimezone(timezone.utc), e.astimezone(timezone.utc)))
    return out


def overlap_intervals(a: str, b: str, now_utc: datetime) -> list[tuple[datetime, datetime]]:
    hits: list[tuple[datetime, datetime]] = []
    for s1, e1 in _daily_windows(a, now_utc):
        for s2, e2 in _daily_windows(b, now_utc):
            s = max(s1, s2)
            e = min(e1, e2)
            if e > s:
                hits.append((s, e))
    hits.sort(key=lambda x: x[0])
    uniq: list[tuple[datetime, datetime]] = []
    for s, e in hits:
        if uniq and s <= uniq[-1][1]:
            uniq[-1] = (uniq[-1][0], max(uniq[-1][1], e))
        else:
            uniq.append((s, e))
    return uniq


def overlap_status(tag: str, now: datetime | None = None) -> dict[str, object]:
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    a, b = OVERLAP_PAIRS[tag]
    intervals = overlap_intervals(a, b, now_utc)
    current = next(((s, e) for s, e in intervals if s <= now_utc < e), None)
    upcoming = next(((s, e) for s, e in intervals if s > now_utc), None)
    remaining = int((current[1] - now_utc).total_seconds()) if current else 0
    until = int((upcoming[0] - now_utc).total_seconds()) if upcoming else 0
    window = current or upcoming
    return {
        "name": tag,
        "legs": [a, b],
        "active": current is not None,
        "utcStart": window[0].isoformat() if window else None,
        "utcEnd": window[1].isoformat() if window else None,
        "remainingSeconds": max(remaining, 0),
        "untilStartSeconds": 0 if current else max(until, 0),
    }


def cash_session_status(name: str, now: datetime | None = None) -> dict[str, object]:
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    tz, start, end = SESSION_WINDOWS[name]
    local = now_utc.astimezone(tz)
    windows = _daily_windows(name, now_utc)
    current = next(((s, e) for s, e in windows if s <= now_utc < e), None)
    upcoming = next(((s, e) for s, e in windows if s > now_utc), None)
    remaining = int((current[1] - now_utc).total_seconds()) if current else 0
    until = int((upcoming[0] - now_utc).total_seconds()) if upcoming else 0
    return {
        "name": name,
        "tz": str(tz),
        "localStart": start.strftime("%H:%M"),
        "localEnd": end.strftime("%H:%M"),
        "localNow": local.strftime("%H:%M"),
        "open": current is not None,
        "utcStart": (current or upcoming)[0].isoformat() if (current or upcoming) else None,
        "utcEnd": (current or upcoming)[1].isoformat() if (current or upcoming) else None,
        "remainingSeconds": max(remaining, 0),
        "untilStartSeconds": 0 if current else max(until, 0),
    }


def hour_timeline(now: datetime | None = None) -> list[dict[str, object]]:
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    day = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    rows = []
    for h in range(24):
        ts = day + timedelta(hours=h, minutes=30)
        active = active_sessions(ts)
        ov = [x for x in active if x in OVERLAP_PAIRS]
        rows.append({"hourUtc": h, "sessions": active, "overlap": ov[0] if ov else None})
    return rows
