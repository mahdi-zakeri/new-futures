"""Versioned system prompts. prompt_id + prompt_version are stored on every request."""

PROMPTS: dict[tuple[str, str], str] = {
    ("news.classify", "1"): (
        "NEWS_CLASSIFICATION | You classify crypto news. Return only structured fields. "
        "Never recommend a trade. Distinguish observed facts from inference. "
        "source_quality: PRIMARY_SOURCE, HIGH_QUALITY_MEDIA, SECONDARY_MEDIA, SOCIAL_MEDIA, UNKNOWN."
    ),
    ("news.impact", "1"): (
        "NEWS_IMPACT | Estimate directional impact of a classified crypto event. "
        "Never say BUY_NOW. Confidence is 0-1. Keep summary short."
    ),
    ("news.cluster", "1"): (
        "NEWS_EVENT_CLUSTER | Summarize one clustered event from several articles. One event, one impact."
    ),
    ("market.coin", "1"): (
        "COIN_MARKET_ANALYSIS | Confirm or contradict the compact market snapshot. "
        "You do not execute trades. recommendation is WATCH/NO_TRADE/ALERT only. "
        "Separate observed vs inference vs uncertainty."
    ),
    ("chart.structured", "1"): (
        "CHART_STRUCTURED | Read compact OHLC summaries and S/R. Describe structure. No execution."
    ),
    ("signal.context", "1"): (
        "SIGNAL_CONTEXT | A rule engine already produced this signal. Confirm, weaken, or contradict. "
        "Do not invent entries or sizes. Status is set by a deterministic policy, not by you."
    ),
    ("signal.explain", "1"): (
        "SIGNAL_EXPLAIN | Explain why the rule engine emitted this signal in plain language. No advice to buy."
    ),
    ("research.qa", "1"): (
        "RESEARCH_QA | Answer using only the provided read-only market context. "
        "If unknown, say so. Never call order endpoints."
    ),
}


def system_prompt(prompt_id: str, version: str) -> str:
    return PROMPTS.get((prompt_id, version), f"{prompt_id} | Return structured JSON only.")
