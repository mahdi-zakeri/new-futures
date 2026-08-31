"""Optional capital-flow confirmation/block. Absent keys leave the strategy result unchanged.

Capital flow is not activity (تحرک) and never executes a trade.
"""

from __future__ import annotations

from typing import Any


def apply_flow_gates(snap: dict[str, Any], cfg: dict[str, Any], res: dict[str, Any]) -> dict[str, Any]:
    reasons = res.setdefault("reasons", {})
    passed = list(reasons.get("passed") or [])
    failed = list(reasons.get("failed") or [])
    flow = snap.get("flow") or {}
    gated = False

    def _fail(msg: str) -> None:
        nonlocal gated
        gated = True
        failed.append(msg)

    def _pass(msg: str) -> None:
        nonlocal gated
        gated = True
        passed.append(msg)

    if cfg.get("min_flow_score") is not None:
        sc = flow.get("capitalFlowScore")
        ok = sc is not None and float(sc) >= float(cfg["min_flow_score"])
        (_pass if ok else _fail)(f"capitalFlowScore {sc} >= {cfg['min_flow_score']}")
    if cfg.get("min_flow_confidence") is not None:
        sc = flow.get("confidence")
        ok = sc is not None and float(sc) >= float(cfg["min_flow_confidence"])
        (_pass if ok else _fail)(f"flow confidence {sc} >= {cfg['min_flow_confidence']}")
    if cfg.get("flow_state"):
        want = str(cfg["flow_state"]).upper()
        got = str(flow.get("flowState") or "").upper()
        (_pass if got == want else _fail)(f"flow state {got} == {want}")
    if cfg.get("flow_bias"):
        want = str(cfg["flow_bias"]).upper()
        got = str(flow.get("flowBias") or "").upper()
        (_pass if got == want else _fail)(f"flow bias {got} == {want}")
    if cfg.get("require_flow"):
        ok = flow.get("capitalFlowScore") is not None
        (_pass if ok else _fail)("capital flow required")
    if cfg.get("block_extreme_leverage"):
        lev = str(flow.get("leveragePressure") or "")
        bad = lev in ("HIGH", "EXTREME") or bool(flow.get("chaseRisk"))
        (_fail if bad else _pass)(f"block extreme leverage ({lev})")
    if cfg.get("block_chase_risk") and flow.get("chaseRisk"):
        _fail("HIGH_CHASE_RISK wait for pullback")
    if not gated:
        return res
    reasons["passed"] = passed
    reasons["failed"] = failed
    if failed:
        res["pass"] = False
    return res
