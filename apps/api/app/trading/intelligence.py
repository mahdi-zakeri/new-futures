"""Pluggable intelligence. Only RuleBasedIntelligenceProvider is implemented.

Future: OpenRouterIntelligenceProvider / MLProvider — do not import or call them here.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class IntelligenceProvider(ABC):
    @abstractmethod
    def analyze_market(self, snapshot: dict[str, Any]) -> dict[str, Any]: ...

    @abstractmethod
    def predict(self, snapshot: dict[str, Any]) -> dict[str, Any] | None: ...

    @abstractmethod
    def explain(self, snapshot: dict[str, Any], signal: dict[str, Any] | None = None) -> dict[str, Any]: ...


class RuleBasedIntelligenceProvider(IntelligenceProvider):
    name = "RuleBasedIntelligenceProvider"

    def analyze_market(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        v = snapshot.get("values") or {}
        tags = snapshot.get("regimeTags") or []
        return {
            "provider": self.name,
            "regimeTags": tags,
            "trend": snapshot.get("trend"),
            "relativeVolume": v.get("relative_volume"),
            "rsi": v.get("RSI"),
            "volatilityClass": v.get("volatility_class"),
            "session": snapshot.get("sessions"),
            "mtf": snapshot.get("mtf"),
        }

    def predict(self, snapshot: dict[str, Any]) -> dict[str, Any] | None:
        # Intentionally unused in this phase. No model, no API, no probability.
        return None

    def explain(self, snapshot: dict[str, Any], signal: dict[str, Any] | None = None) -> dict[str, Any]:
        if signal:
            return {
                "provider": self.name,
                "kind": "RULE_CONFIDENCE_SCORE",
                "score": signal.get("confidenceScore"),
                "meaning": "satisfied rule-condition strength / 100, not a probability of profit",
                "passed": (signal.get("reasons") or {}).get("passed") or [],
                "failed": (signal.get("reasons") or {}).get("failed") or [],
                "warnings": (signal.get("reasons") or {}).get("warnings") or [],
            }
        return {"provider": self.name, "analysis": self.analyze_market(snapshot)}


def get_provider() -> IntelligenceProvider:
    return RuleBasedIntelligenceProvider()
