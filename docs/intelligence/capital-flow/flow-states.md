# Flow states

Deterministic labels. Rules in `score.py` `_state`. Hypotheses, not certainties.

| State | Typical evidence |
|-------|------------------|
| NEUTRAL | Low RVOL and small price change |
| ACCUMULATION / INFLOW / BULLISH_EXPANSION | Price↑, OI↑, rising RVOL |
| DISTRIBUTION / OUTFLOW / BEARISH_EXPANSION | Price↓ with participation |
| SHORT_COVERING_HYPOTHESIS | Price↑, OI↓, high volume; liquidations missing |
| LONG_CLOSING_HYPOTHESIS | Price↓, OI↓, high volume |
| CAPITULATION | Climax volume + sharp decline + OI↓ |
| LEVERAGE_BUILDUP | Expansion + high |funding| + OI↑ |
| LEVERAGE_RESET | OI↓ with quiet price |
| FLOW_DIVERGENCE | Price vs tape or unresolved price vs OI |
| EXTENDED_MOVE | Large bar + high RVOL + HIGH/EXTREME leverage → wait, do not chase |
| SHORT_SQUEEZE / LONG_SQUEEZE | Require liquidation prints — currently never |
| UNKNOWN | Insufficient mass (should be rare; NEUTRAL used when bars exist) |
