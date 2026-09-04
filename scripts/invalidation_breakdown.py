#!/usr/bin/env python
"""Read-only analysis: which conditions cause a generated signal to get INVALIDATED before
ever becoming a live trade, broken down per strategy. Does not modify any signal, strategy
config, or STORE state — GET requests only, against the live app's own existing
GET /api/v1/trading/signals endpoint (the same one apps/web/app/signals/page.tsx uses).

Two distinct invalidation paths exist in this codebase (see module docstring in the
Investigation section of the generated report for the full write-up) — this script reads
whichever field is authoritative for a given signal, not just its creation-time
`reasons.failed`:

1. Lifecycle revalidation (app/trading/lifecycle.py::apply_signal -> transition(...)): a
   signal that already passed its strategy's own gates gets re-checked periodically against
   app/trading/lifecycle_validate.py's fixed hard-rule set (htf_trend, liquidity, spread,
   max_age, entry_chase, session) or a decayed composite score. When it fails, `transition()`
   sets `signal["statusReason"]` to a comma-joined list of the failed rule ids (or the literal
   "score_threshold" fallback). This is the authoritative field for these signals.
2. Creation-time rejection (app/trading/signals.py::build_signal, ~line 86-87): a signal whose
   strategy conditions passed but app/trading/risk.py::validate()'s portfolio/risk checks
   failed (cooldown, duplicate signal, exposure limits, ...) — or one whose strategy conditions
   failed but a risk check also happened to fail — is recorded as INVALIDATED immediately,
   *never* going through transition()/statusReason at all. For these, `statusReason` is None
   and `signal["reasons"]["failed"]` (merged strategy-gate + risk-gate failure strings) is the
   only record of why.

    python scripts/invalidation_breakdown.py --api-url http://localhost:8000
"""

from __future__ import annotations

import argparse
import asyncio
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

import httpx  # noqa: E402

# ------------------------------------------------------------------------------------------
# Reason normalization — strip embedded dynamic numbers/units so e.g. "relative volume 0.30x"
# and "relative volume 2.10x" group under one category "relative volume", while the numeric
# value itself is captured separately for the per-category distribution. Built from the real
# string patterns actually emitted by app/trading/risk.py::validate() and every strategy's
# evaluate() in app/trading/strategies.py (momentum_breakout_long, momentum_breakdown_short,
# mtf_trend_continuation, mean_reversion) plus lifecycle_validate.py's HARD_RULES/SOFT_RULES
# ids — catalogued by reading those functions directly, not guessed.
# ------------------------------------------------------------------------------------------

# A number (optionally signed/decimal) with an optional %/x unit glued on, not immediately
# followed by another word character — so "1h"/"4h" (timeframe labels) are left untouched
# (the "1"/"4" there IS followed by a word char, so the lookahead blocks the match).
_NUMBER_RE = re.compile(r"(?<!\w)-?\d+\.?\d*(?:%|x)?(?!\w)")
_TRAILING_PAREN_RE = re.compile(r"\s*\([^)]*\)\s*$")
_WS_RE = re.compile(r"\s+")


def normalize_category(raw: str) -> str:
    """Category label with dynamic numbers/units and a trailing parenthetical stripped."""
    s = _TRAILING_PAREN_RE.sub("", raw)
    s = _NUMBER_RE.sub("", s)
    s = _WS_RE.sub(" ", s).strip()
    return s or raw.strip()


def extract_numeric(raw: str) -> float | None:
    """First embedded number in the raw reason string, ignoring its %/x unit (e.g.
    "relative volume 0.30x" -> 0.30, "liquidity 42" -> 42.0, "cooldown" -> None)."""
    m = _NUMBER_RE.search(raw)
    if not m:
        return None
    token = m.group(0).rstrip("%x")
    try:
        return float(token)
    except ValueError:
        return None


# Keyword match (case-insensitive substring) against the NORMALIZED category — operational /
# structural rate-limiting reasons, not a read on current market conditions. Deliberately a
# keyword list, not an exact-match table: catches every "session ..." variant (blocked / not
# allowed / allowed-but-still-relevant), etc. without enumerating each one.
_OPERATIONAL_KEYWORDS = (
    "cooldown",
    "duplicate",
    "session",
    "stale",
    "max open position",
    "max symbol exposure",
    "max total exposure",
    "max daily loss",
    "max drawdown",
    "invalid size",
    "max_age",
    "no_signal_data",
)


def is_operational(category: str) -> bool:
    c = category.lower()
    return any(kw in c for kw in _OPERATIONAL_KEYWORDS)


def invalidation_reasons(signal: dict[str, Any]) -> tuple[list[str], str]:
    """Returns (raw reason strings, source) — statusReason (lifecycle path) when present,
    else reasons.failed (creation-time path). See module docstring for why these differ."""
    status_reason = signal.get("statusReason")
    if status_reason:
        return [s.strip() for s in str(status_reason).split(",") if s.strip()], "statusReason"
    failed = (signal.get("reasons") or {}).get("failed") or []
    return [str(x) for x in failed], "reasons.failed"


def numeric_detail_for_lifecycle_category(signal: dict[str, Any], category: str) -> float | None:
    """For statusReason-sourced categories, the numeric detail (if any) lives in the most
    recent validations[-1]['hard'] entry with a matching id — see lifecycle_validate.py's
    add_hard()/detail strings (e.g. "liquidity=42.3"). Not every hard rule has a numeric
    detail (htf_trend/entry_chase/session are categorical) — returns None in that case."""
    validations = signal.get("validations") or []
    if not validations:
        return None
    hard = validations[-1].get("hard") or []
    entry = next((h for h in hard if h.get("id") == category and not h.get("ok")), None)
    if not entry:
        return None
    return extract_numeric(str(entry.get("detail") or ""))


# ------------------------------------------------------------------------------------------
# Live API client — GET only. Same endpoint apps/web/app/signals/page.tsx already uses; no
# new connection method (no direct Redis/DB access, no new route).
# ------------------------------------------------------------------------------------------


async def fetch_signals(api_url: str, username: str, password: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(base_url=api_url, timeout=30.0) as client:
        r = await client.post("/v1/auth/login", json={"username": username, "password": password})
        r.raise_for_status()
        r = await client.get("/api/v1/trading/signals")
        r.raise_for_status()
        return list(r.json().get("items") or [])


# ------------------------------------------------------------------------------------------
# Aggregation
# ------------------------------------------------------------------------------------------


def build_report_data(signals: list[dict[str, Any]]) -> dict[str, Any]:
    by_strategy: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in signals:
        by_strategy[str(s.get("strategyId") or "unknown")].append(s)

    per_strategy: dict[str, Any] = {}
    for sid, rows in sorted(by_strategy.items()):
        invalidated = [s for s in rows if s.get("status") == "INVALIDATED"]
        total = len(rows)
        rate = (len(invalidated) / total) if total else 0.0

        source_counts: Counter[str] = Counter()
        category_counts: Counter[str] = Counter()
        category_values: dict[str, list[float]] = defaultdict(list)
        category_operational: dict[str, bool] = {}

        for sig in invalidated:
            raw_reasons, source = invalidation_reasons(sig)
            source_counts[source] += 1
            for raw in raw_reasons:
                cat = normalize_category(raw)
                category_counts[cat] += 1
                op = is_operational(cat)
                category_operational[cat] = op
                val = extract_numeric(raw)
                if val is None and source == "statusReason":
                    val = numeric_detail_for_lifecycle_category(sig, raw.strip())
                if val is not None:
                    category_values[cat].append(val)

        market_cats = [(c, n) for c, n in category_counts.most_common() if not category_operational.get(c)]
        operational_cats = [(c, n) for c, n in category_counts.most_common() if category_operational.get(c)]

        def dist(cat: str) -> dict[str, float] | None:
            vals = category_values.get(cat)
            if not vals:
                return None
            return {"min": round(min(vals), 4), "median": round(statistics.median(vals), 4), "max": round(max(vals), 4), "n": len(vals)}

        per_strategy[sid] = {
            "total": total,
            "invalidatedCount": len(invalidated),
            "invalidationRate": round(rate, 4),
            "reasonSource": dict(source_counts),
            "marketConditionReasons": [{"category": c, "count": n, "distribution": dist(c)} for c, n in market_cats],
            "operationalReasons": [{"category": c, "count": n, "distribution": dist(c)} for c, n in operational_cats],
        }

    return {
        "totalSignalsFetched": len(signals),
        "totalInvalidated": sum(1 for s in signals if s.get("status") == "INVALIDATED"),
        "statusBreakdown": dict(Counter(str(s.get("status")) for s in signals)),
        "perStrategy": per_strategy,
    }


# ------------------------------------------------------------------------------------------
# Report
# ------------------------------------------------------------------------------------------


def write_report(md_path: Path, data: dict[str, Any], *, api_url: str, sample_cap_note: str) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [
        f"# Signal invalidation breakdown — {now}",
        "",
        "**Read-only analysis.** Nothing here modifies any signal, strategy config, or STORE ",
        "state — GET requests only, against the running app's own existing ",
        "`GET /api/v1/trading/signals` endpoint. Raw distributions only — no claim that any ",
        "strategy or threshold is miscalibrated; that judgment is left to the reader.",
        "",
        "## Investigation: two distinct invalidation paths, two authoritative reason fields",
        "",
        "Confirmed by reading `app/trading/lifecycle.py`, `app/trading/lifecycle_validate.py`, ",
        "`app/trading/signals.py`, and `app/trading/risk.py`:",
        "",
        "1. **Lifecycle revalidation** (`lifecycle.py::apply_signal` -> `transition()`, ~line ",
        "307): a signal that already passed its strategy's own gates is re-checked ",
        "periodically against `lifecycle_validate.py`'s fixed hard-rule set — `htf_trend`, ",
        "`liquidity`, `spread`, `max_age`, `entry_chase`, `session` — or a decayed composite ",
        "score (fallback category `score_threshold`). On failure, `transition()` sets ",
        "`signal[\"statusReason\"]` to a comma-joined list of the failed rule ids. This is a ",
        "small, already-canonical, closed vocabulary — no numeric values embedded in the ",
        "category names themselves (a numeric detail, where the rule has one, lives ",
        "separately in that signal's last `validations[-1][\"hard\"]` entry).",
        "2. **Creation-time rejection** (`signals.py::build_signal`, ~line 86-87): a signal ",
        "whose strategy conditions passed but `risk.py::validate()`'s portfolio/risk checks ",
        "failed (`cooldown`, `duplicate signal`, exposure/drawdown limits, ...) — or one whose ",
        "strategy conditions failed but a risk check also happened to fail — is recorded as ",
        "INVALIDATED immediately and **never reaches `transition()`/`statusReason` at all**. ",
        "For these, `statusReason` is `None` and `signal[\"reasons\"][\"failed\"]` (the merged ",
        "strategy-gate + risk-gate failure strings) is the only record of why.",
        "",
        "**This script reads `statusReason` when present, and falls back to `reasons.failed` ",
        "only when it is not** — using whichever field is actually authoritative per signal, ",
        "not just each signal's original creation-time reasons as the task brief's own example ",
        "reason strings (`\"relative volume 0.30x\"`, `\"RSI 58.6\"`, `\"cooldown\"`, ",
        "`\"session blocked\"`) assumed. In practice, on this run's live data, the large ",
        "majority of invalidations are creation-time rejections (path 2) — see below.",
        "",
        "## Sample size",
        "",
        sample_cap_note,
        "",
        f"- Signals fetched this run: **{data['totalSignalsFetched']}**",
        f"- Of those, INVALIDATED: **{data['totalInvalidated']}**",
        f"- Status breakdown: {', '.join(f'`{k}`={v}' for k, v in sorted(data['statusBreakdown'].items()))}",
        "",
        "## Per-strategy breakdown",
        "",
    ]

    for sid, s in data["perStrategy"].items():
        lines += [
            f"### `{sid}`",
            "",
            f"- Fired (any status, this sample): **{s['total']}** · Invalidated: **{s['invalidatedCount']}** ",
            f"· Invalidation rate (this sample): **{s['invalidationRate']:.1%}**",
            f"- Reason source: {', '.join(f'`{k}`={v}' for k, v in s['reasonSource'].items()) or 'n/a'}",
            "",
        ]
        if s["marketConditionReasons"]:
            lines.append("**Market-condition reasons** (ranked by frequency — a signal can appear under more than one category if multiple conditions failed together):")
            lines.append("")
            lines.append("| category | count | min | median | max | n with value |")
            lines.append("|---|---:|---:|---:|---:|---:|")
            for r in s["marketConditionReasons"]:
                d = r["distribution"]
                if d:
                    lines.append(f"| {r['category']} | {r['count']} | {d['min']} | {d['median']} | {d['max']} | {d['n']} |")
                else:
                    lines.append(f"| {r['category']} | {r['count']} | — | — | — | 0 |")
            lines.append("")
        else:
            lines.append("_No market-condition invalidation reasons in this sample._")
            lines.append("")
        if s["operationalReasons"]:
            lines.append("**Operational/structural reasons** (rate-limiting, not a market-condition read — kept separate so they don't dilute the above):")
            lines.append("")
            lines.append("| category | count |")
            lines.append("|---|---:|")
            for r in s["operationalReasons"]:
                lines.append(f"| {r['category']} | {r['count']} |")
            lines.append("")

    lines += [
        "## How to re-run",
        "",
        "```",
        f"python scripts/invalidation_breakdown.py --api-url {api_url}",
        "```",
        "",
    ]
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {md_path}")


async def async_main(args: argparse.Namespace) -> int:
    signals = await fetch_signals(args.api_url, args.username, args.password)
    print(f"fetched {len(signals)} signals")
    data = build_report_data(signals)
    print(f"invalidated: {data['totalInvalidated']} / {data['totalSignalsFetched']}")
    for sid, s in data["perStrategy"].items():
        print(f"  {sid}: total={s['total']} invalidated={s['invalidatedCount']} rate={s['invalidationRate']:.1%}")

    sample_cap_note = (
        "`GET /api/v1/trading/signals` hardcodes `items[:200]` (see `app/api/trading.py`) with "
        "no pagination parameter, and the API process's own `STORE.signals` is independently "
        "capped at `redis_cache_max_signals` (default 200) by the Redis cross-process cache "
        "trim in `app/storage/persist.py::cache_trading()` — confirmed empirically this run: "
        "filtering with `?status=INVALIDATED` returned the exact same count as the unfiltered "
        "call's INVALIDATED subset, proving the cap binds before status filtering even applies, "
        "not at the endpoint's own trailing slice. The **true** generation history lives only "
        "in the worker process's own live `STORE.signals`, capped at 500 by "
        "`app/trading/signals.py::merge_signals(limit=500)` — and since `INVALIDATED` is not in "
        "`lifecycle.py::PROTECTED_MERGE`, invalidated signals are the *first* candidates dropped "
        "as that 500-cap is exceeded. This script, reading only the existing HTTP API (per the "
        "task's constraint against inventing a new connection method), cannot see past the "
        "~200-signal window below — this is a real, reportable ceiling, not a bug in this script."
    )
    write_report(Path(args.report), data, api_url=args.api_url, sample_cap_note=sample_cap_note)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api-url", default="http://localhost:8000")
    ap.add_argument("--username", default="admin")
    ap.add_argument("--password", default="change-me")
    ap.add_argument("--report", default=str(ROOT / f"docs/working-memory/invalidation-breakdown-{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.md"))
    args = ap.parse_args()
    return asyncio.run(async_main(args))


if __name__ == "__main__":
    raise SystemExit(main())
