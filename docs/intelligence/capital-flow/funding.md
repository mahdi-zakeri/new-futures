# Funding

Positive funding is **not** bullish. It is crowding cost.

Used: current ticker rate, velocity vs `flow_funding_prev`. Feature-engine `funding_percentile` is still a stub (50) — not treated as a real percentile here.

High |funding| + rising OI → leverage pressure / `LEVERAGE_BUILDUP` when other expansion rules match.

Extreme funding emits `EXTREME_FUNDING` alert: crowding risk, not direction.
