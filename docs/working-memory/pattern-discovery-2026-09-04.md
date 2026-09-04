# Pattern discovery — 2026-09-04

**kind:** `SIMULATED_HISTORICAL_OUTCOME` — historical numbers describe these bars only, 
not a forecast. DISCOVER+VALIDATE only; nothing here was auto-promoted into STRATEGIES.

**Survivorship bias:** only currently-listed symbols were scanned — delisted contracts 
are excluded from this universe entirely, which structurally biases every result toward 
symbols that survived. **Not a guarantee of future performance.**

## Run parameters

- Universe: BTC_USDT, ETH_USDT, SOL_USDT
- Timeframe: `4h` · lookback: 365d · forward horizon: 6 bars
- Favorable threshold: ±3.00%
- Guards: min sample size 30, min distinct symbols 3, 
max stacked conditions 3, baseline multiple 1.5x
- Walk-forward: is_bars=180, oos_bars=60
- Runtime: 243.0s · candidate (condition-set, direction) pairs evaluated: 858

## Data depth (this run)

| symbol | bars | span (days) |
|---|---:|---:|
| BTC_USDT | 4000 | 666 |
| ETH_USDT | 4000 | 666 |
| SOL_USDT | 4000 | 666 |

## Condition vocabulary scope

Drawn from `custom_builder()`'s field set (`strategies.py`) restricted to the 
`compute_features()`-derived subset — RSI, ATR_percentage, volatility_ratio/_class/
_percentile, relative_volume, breakout_up, breakdown, range_high/low_N, trend, etc. 
Activity/flow/news-derived fields (`HIGH_ACTIVITY`, `capital_flow_score`, `news_impact`, 
...) need live board state (OI, depth, deals, a news feed) this offline miner does not 
have — out of scope here. Funding-rate history (`rest.py::funding_history()`) was also 
left out: aligning 8h funding settlements to arbitrary bar timeframes is real added 
complexity, deferred as documented future scope, not blocking this deliverable.

## Baseline (Arm B — unconditional)

Across every closed bar in the universe, the unconditional rate of a ±3.00% 
move over the next 6 bars was **13.68%** (n=11802). 
Every surviving candidate below must clear this by the stated baseline multiple.

## Surviving candidates

**159** distinct surviving condition-sets after de-duplication (11 dropped as exact-duplicate firing sets — a redundant extra condition that never changed which bars fired, kept only the simplest explanation). Showing the top **20** by win-rate-over-baseline gap below; the full de-duplicated list is in the companion JSON.

### 1. LONG: RSI < 30 AND relative_volume >= 2.0 AND ATR_percentage >= 3.0

- Sample: **61** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **45.90%** vs baseline 13.68% (3.35x)
- Expectancy (mean forward return per firing): 2.71%
- Walk-forward: IS mean 58.33% · OOS mean 47.02% · robustness `OK` (14 windows)
- Complexity: 3 condition(s) — ⚠️ LOW_EVIDENCE_FOR_COMPLEXITY

**Checklist:** "IF RSI < 30 AND relative_volume >= 2.0 AND ATR_percentage >= 3.0 THEN historically P(favorable 6-bar move) = 46%, based on 61 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_1",
  "name": "Discovered LONG #1 (3 cond, n=61)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "RSI",
      "op": "<",
      "value": 30
    },
    {
      "field": "relative_volume",
      "op": ">=",
      "value": 2.0
    },
    {
      "field": "ATR_percentage",
      "op": ">=",
      "value": 3.0
    }
  ],
  "config": {}
}
```

### 2. LONG: RSI < 30 AND ATR_percentage >= 3.0 AND breakdown = 1.0

- Sample: **53** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **43.40%** vs baseline 13.68% (3.17x)
- Expectancy (mean forward return per firing): 2.58%
- Walk-forward: IS mean 50.64% · OOS mean 46.79% · robustness `OK` (13 windows)
- Complexity: 3 condition(s) — ⚠️ LOW_EVIDENCE_FOR_COMPLEXITY

**Checklist:** "IF RSI < 30 AND ATR_percentage >= 3.0 AND breakdown = 1.0 THEN historically P(favorable 6-bar move) = 43%, based on 53 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_2",
  "name": "Discovered LONG #2 (3 cond, n=53)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "RSI",
      "op": "<",
      "value": 30
    },
    {
      "field": "ATR_percentage",
      "op": ">=",
      "value": 3.0
    },
    {
      "field": "breakdown",
      "op": "=",
      "value": "1.0"
    }
  ],
  "config": {}
}
```

### 3. LONG: relative_volume >= 2.0 AND trend = TREND_UP AND volatility_class = EXTREME

- Sample: **40** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **42.50%** vs baseline 13.68% (3.11x)
- Expectancy (mean forward return per firing): 2.51%
- Walk-forward: IS mean 25.00% · OOS mean 0.00% · robustness `OK` (2 windows)
- Complexity: 3 condition(s) — ⚠️ LOW_EVIDENCE_FOR_COMPLEXITY

**Checklist:** "IF relative_volume >= 2.0 AND trend = TREND_UP AND volatility_class = EXTREME THEN historically P(favorable 6-bar move) = 42%, based on 40 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_3",
  "name": "Discovered LONG #3 (3 cond, n=40)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "relative_volume",
      "op": ">=",
      "value": 2.0
    },
    {
      "field": "trend",
      "op": "=",
      "value": "TREND_UP"
    },
    {
      "field": "volatility_class",
      "op": "=",
      "value": "EXTREME"
    }
  ],
  "config": {}
}
```

### 4. LONG: ATR_percentage >= 3.0 AND breakdown = 1.0

- Sample: **64** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **42.19%** vs baseline 13.68% (3.08x)
- Expectancy (mean forward return per firing): 2.20%
- Walk-forward: IS mean 47.94% · OOS mean 44.90% · robustness `OK` (17 windows)
- Complexity: 2 condition(s)

**Checklist:** "IF ATR_percentage >= 3.0 AND breakdown = 1.0 THEN historically P(favorable 6-bar move) = 42%, based on 64 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_4",
  "name": "Discovered LONG #4 (2 cond, n=64)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "ATR_percentage",
      "op": ">=",
      "value": 3.0
    },
    {
      "field": "breakdown",
      "op": "=",
      "value": "1.0"
    }
  ],
  "config": {}
}
```

### 5. LONG: RSI < 30 AND relative_volume >= 1.5 AND ATR_percentage >= 3.0

- Sample: **94** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **41.49%** vs baseline 13.68% (3.03x)
- Expectancy (mean forward return per firing): 2.44%
- Walk-forward: IS mean 42.33% · OOS mean 35.16% · robustness `OK` (18 windows)
- Complexity: 3 condition(s)

**Checklist:** "IF RSI < 30 AND relative_volume >= 1.5 AND ATR_percentage >= 3.0 THEN historically P(favorable 6-bar move) = 41%, based on 94 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_5",
  "name": "Discovered LONG #5 (3 cond, n=94)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "RSI",
      "op": "<",
      "value": 30
    },
    {
      "field": "relative_volume",
      "op": ">=",
      "value": 1.5
    },
    {
      "field": "ATR_percentage",
      "op": ">=",
      "value": 3.0
    }
  ],
  "config": {}
}
```

### 6. LONG: relative_volume >= 2.0 AND ATR_percentage >= 3.0 AND breakdown = 1.0

- Sample: **46** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **41.30%** vs baseline 13.68% (3.02x)
- Expectancy (mean forward return per firing): 2.51%
- Walk-forward: IS mean 44.64% · OOS mean 42.86% · robustness `OK` (14 windows)
- Complexity: 3 condition(s) — ⚠️ LOW_EVIDENCE_FOR_COMPLEXITY

**Checklist:** "IF relative_volume >= 2.0 AND ATR_percentage >= 3.0 AND breakdown = 1.0 THEN historically P(favorable 6-bar move) = 41%, based on 46 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_6",
  "name": "Discovered LONG #6 (3 cond, n=46)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "relative_volume",
      "op": ">=",
      "value": 2.0
    },
    {
      "field": "ATR_percentage",
      "op": ">=",
      "value": 3.0
    },
    {
      "field": "breakdown",
      "op": "=",
      "value": "1.0"
    }
  ],
  "config": {}
}
```

### 7. LONG: RSI > 70 AND volatility_percentile >= 90 AND volatility_class = EXTREME

- Sample: **90** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **41.11%** vs baseline 13.68% (3.00x)
- Expectancy (mean forward return per firing): 2.05%
- Walk-forward: IS mean 30.00% · OOS mean 30.00% · robustness `OK` (2 windows)
- Complexity: 3 condition(s)

**Checklist:** "IF RSI > 70 AND volatility_percentile >= 90 AND volatility_class = EXTREME THEN historically P(favorable 6-bar move) = 41%, based on 90 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_7",
  "name": "Discovered LONG #7 (3 cond, n=90)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "RSI",
      "op": ">",
      "value": 70
    },
    {
      "field": "volatility_percentile",
      "op": ">=",
      "value": 90
    },
    {
      "field": "volatility_class",
      "op": "=",
      "value": "EXTREME"
    }
  ],
  "config": {}
}
```

### 8. LONG: ATR_percentage >= 3.0 AND volatility_percentile >= 90 AND breakdown = 1.0

- Sample: **49** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **40.82%** vs baseline 13.68% (2.98x)
- Expectancy (mean forward return per firing): 2.31%
- Walk-forward: IS mean 28.33% · OOS mean 36.33% · robustness `OK` (10 windows)
- Complexity: 3 condition(s) — ⚠️ LOW_EVIDENCE_FOR_COMPLEXITY

**Checklist:** "IF ATR_percentage >= 3.0 AND volatility_percentile >= 90 AND breakdown = 1.0 THEN historically P(favorable 6-bar move) = 41%, based on 49 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_8",
  "name": "Discovered LONG #8 (3 cond, n=49)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "ATR_percentage",
      "op": ">=",
      "value": 3.0
    },
    {
      "field": "volatility_percentile",
      "op": ">=",
      "value": 90
    },
    {
      "field": "breakdown",
      "op": "=",
      "value": "1.0"
    }
  ],
  "config": {}
}
```

### 9. LONG: RSI < 30 AND ATR_percentage >= 3.0

- Sample: **299** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **40.13%** vs baseline 13.68% (2.93x)
- Expectancy (mean forward return per firing): 1.25%
- Walk-forward: IS mean 48.48% · OOS mean 39.45% · robustness `OK` (25 windows)
- Complexity: 2 condition(s)

**Checklist:** "IF RSI < 30 AND ATR_percentage >= 3.0 THEN historically P(favorable 6-bar move) = 40%, based on 299 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_9",
  "name": "Discovered LONG #9 (2 cond, n=299)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "RSI",
      "op": "<",
      "value": 30
    },
    {
      "field": "ATR_percentage",
      "op": ">=",
      "value": 3.0
    }
  ],
  "config": {}
}
```

### 10. LONG: ATR_percentage >= 3.0 AND breakdown = 1.0 AND trend = TREND_DOWN

- Sample: **60** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **40.00%** vs baseline 13.68% (2.92x)
- Expectancy (mean forward return per firing): 2.13%
- Walk-forward: IS mean 43.93% · OOS mean 45.00% · robustness `OK` (14 windows)
- Complexity: 3 condition(s) — ⚠️ LOW_EVIDENCE_FOR_COMPLEXITY

**Checklist:** "IF ATR_percentage >= 3.0 AND breakdown = 1.0 AND trend = TREND_DOWN THEN historically P(favorable 6-bar move) = 40%, based on 60 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_10",
  "name": "Discovered LONG #10 (3 cond, n=60)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "ATR_percentage",
      "op": ">=",
      "value": 3.0
    },
    {
      "field": "breakdown",
      "op": "=",
      "value": "1.0"
    },
    {
      "field": "trend",
      "op": "=",
      "value": "TREND_DOWN"
    }
  ],
  "config": {}
}
```

### 11. LONG: relative_volume >= 1.5 AND trend = TREND_UP AND volatility_class = EXTREME

- Sample: **64** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **39.06%** vs baseline 13.68% (2.85x)
- Expectancy (mean forward return per firing): 1.83%
- Walk-forward: IS mean 19.44% · OOS mean 11.11% · robustness `OK` (3 windows)
- Complexity: 3 condition(s) — ⚠️ LOW_EVIDENCE_FOR_COMPLEXITY

**Checklist:** "IF relative_volume >= 1.5 AND trend = TREND_UP AND volatility_class = EXTREME THEN historically P(favorable 6-bar move) = 39%, based on 64 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_11",
  "name": "Discovered LONG #11 (3 cond, n=64)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "relative_volume",
      "op": ">=",
      "value": 1.5
    },
    {
      "field": "trend",
      "op": "=",
      "value": "TREND_UP"
    },
    {
      "field": "volatility_class",
      "op": "=",
      "value": "EXTREME"
    }
  ],
  "config": {}
}
```

### 12. LONG: RSI < 30 AND ATR_percentage >= 3.0 AND volatility_percentile >= 90

- Sample: **204** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **38.73%** vs baseline 13.68% (2.83x)
- Expectancy (mean forward return per firing): 1.68%
- Walk-forward: IS mean 47.44% · OOS mean 28.68% · robustness `OK` (19 windows)
- Complexity: 3 condition(s)

**Checklist:** "IF RSI < 30 AND ATR_percentage >= 3.0 AND volatility_percentile >= 90 THEN historically P(favorable 6-bar move) = 39%, based on 204 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_12",
  "name": "Discovered LONG #12 (3 cond, n=204)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "RSI",
      "op": "<",
      "value": 30
    },
    {
      "field": "ATR_percentage",
      "op": ">=",
      "value": 3.0
    },
    {
      "field": "volatility_percentile",
      "op": ">=",
      "value": 90
    }
  ],
  "config": {}
}
```

### 13. LONG: RSI > 70 AND relative_volume >= 2.0 AND volatility_percentile >= 90

- Sample: **58** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **37.93%** vs baseline 13.68% (2.77x)
- Expectancy (mean forward return per firing): 2.45%
- Walk-forward: IS mean 10.00% · OOS mean 10.00% · robustness `OK` (11 windows)
- Complexity: 3 condition(s) — ⚠️ LOW_EVIDENCE_FOR_COMPLEXITY

**Checklist:** "IF RSI > 70 AND relative_volume >= 2.0 AND volatility_percentile >= 90 THEN historically P(favorable 6-bar move) = 38%, based on 58 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_13",
  "name": "Discovered LONG #13 (3 cond, n=58)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "RSI",
      "op": ">",
      "value": 70
    },
    {
      "field": "relative_volume",
      "op": ">=",
      "value": 2.0
    },
    {
      "field": "volatility_percentile",
      "op": ">=",
      "value": 90
    }
  ],
  "config": {}
}
```

### 14. LONG: RSI < 30 AND ATR_percentage >= 3.0 AND trend = TREND_DOWN

- Sample: **282** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **37.59%** vs baseline 13.68% (2.75x)
- Expectancy (mean forward return per firing): 1.04%
- Walk-forward: IS mean 41.10% · OOS mean 37.82% · robustness `OK` (22 windows)
- Complexity: 3 condition(s)

**Checklist:** "IF RSI < 30 AND ATR_percentage >= 3.0 AND trend = TREND_DOWN THEN historically P(favorable 6-bar move) = 38%, based on 282 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_14",
  "name": "Discovered LONG #14 (3 cond, n=282)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "RSI",
      "op": "<",
      "value": 30
    },
    {
      "field": "ATR_percentage",
      "op": ">=",
      "value": 3.0
    },
    {
      "field": "trend",
      "op": "=",
      "value": "TREND_DOWN"
    }
  ],
  "config": {}
}
```

### 15. LONG: RSI > 70 AND relative_volume >= 2.0 AND volatility_class = HIGH

- Sample: **43** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **37.21%** vs baseline 13.68% (2.72x)
- Expectancy (mean forward return per firing): 1.90%
- Walk-forward: IS mean 28.85% · OOS mean 30.77% · robustness `OK` (13 windows)
- Complexity: 3 condition(s) — ⚠️ LOW_EVIDENCE_FOR_COMPLEXITY

**Checklist:** "IF RSI > 70 AND relative_volume >= 2.0 AND volatility_class = HIGH THEN historically P(favorable 6-bar move) = 37%, based on 43 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_15",
  "name": "Discovered LONG #15 (3 cond, n=43)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "RSI",
      "op": ">",
      "value": 70
    },
    {
      "field": "relative_volume",
      "op": ">=",
      "value": 2.0
    },
    {
      "field": "volatility_class",
      "op": "=",
      "value": "HIGH"
    }
  ],
  "config": {}
}
```

### 16. LONG: RSI > 70 AND relative_volume >= 2.0 AND volatility_class = EXTREME

- Sample: **33** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **36.36%** vs baseline 13.68% (2.66x)
- Expectancy (mean forward return per firing): 2.19%
- Walk-forward: IS mean 0.00% · OOS mean 0.00% · robustness `OK` (2 windows)
- Complexity: 3 condition(s) — ⚠️ LOW_EVIDENCE_FOR_COMPLEXITY

**Checklist:** "IF RSI > 70 AND relative_volume >= 2.0 AND volatility_class = EXTREME THEN historically P(favorable 6-bar move) = 36%, based on 33 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_16",
  "name": "Discovered LONG #16 (3 cond, n=33)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "RSI",
      "op": ">",
      "value": 70
    },
    {
      "field": "relative_volume",
      "op": ">=",
      "value": 2.0
    },
    {
      "field": "volatility_class",
      "op": "=",
      "value": "EXTREME"
    }
  ],
  "config": {}
}
```

### 17. LONG: RSI > 70 AND trend = TREND_UP AND volatility_class = EXTREME

- Sample: **116** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **36.21%** vs baseline 13.68% (2.65x)
- Expectancy (mean forward return per firing): 1.75%
- Walk-forward: IS mean 32.14% · OOS mean 25.00% · robustness `OK` (2 windows)
- Complexity: 3 condition(s)

**Checklist:** "IF RSI > 70 AND trend = TREND_UP AND volatility_class = EXTREME THEN historically P(favorable 6-bar move) = 36%, based on 116 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_17",
  "name": "Discovered LONG #17 (3 cond, n=116)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "RSI",
      "op": ">",
      "value": 70
    },
    {
      "field": "trend",
      "op": "=",
      "value": "TREND_UP"
    },
    {
      "field": "volatility_class",
      "op": "=",
      "value": "EXTREME"
    }
  ],
  "config": {}
}
```

### 18. SHORT: RSI > 70 AND relative_volume >= 2.0 AND trend = RANGE

- Sample: **33** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **36.36%** vs baseline 13.85% (2.62x)
- Expectancy (mean forward return per firing): -2.14%
- Walk-forward: IS mean 43.75% · OOS mean 47.92% · robustness `OK` (8 windows)
- Complexity: 3 condition(s) — ⚠️ LOW_EVIDENCE_FOR_COMPLEXITY

**Checklist:** "IF RSI > 70 AND relative_volume >= 2.0 AND trend = RANGE THEN historically P(favorable 6-bar move) = 36%, based on 33 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_18",
  "name": "Discovered SHORT #18 (3 cond, n=33)",
  "direction": "SHORT",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "RSI",
      "op": ">",
      "value": 70
    },
    {
      "field": "relative_volume",
      "op": ">=",
      "value": 2.0
    },
    {
      "field": "trend",
      "op": "=",
      "value": "RANGE"
    }
  ],
  "config": {}
}
```

### 19. LONG: relative_volume >= 2.0 AND ATR_percentage >= 3.0 AND volatility_percentile >= 90

- Sample: **72** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **36.11%** vs baseline 13.68% (2.64x)
- Expectancy (mean forward return per firing): 2.28%
- Walk-forward: IS mean 37.97% · OOS mean 30.80% · robustness `OK` (23 windows)
- Complexity: 3 condition(s) — ⚠️ LOW_EVIDENCE_FOR_COMPLEXITY

**Checklist:** "IF relative_volume >= 2.0 AND ATR_percentage >= 3.0 AND volatility_percentile >= 90 THEN historically P(favorable 6-bar move) = 36%, based on 72 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_19",
  "name": "Discovered LONG #19 (3 cond, n=72)",
  "direction": "LONG",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "relative_volume",
      "op": ">=",
      "value": 2.0
    },
    {
      "field": "ATR_percentage",
      "op": ">=",
      "value": 3.0
    },
    {
      "field": "volatility_percentile",
      "op": ">=",
      "value": 90
    }
  ],
  "config": {}
}
```

### 20. SHORT: ATR_percentage >= 3.0 AND trend = TREND_UP AND volatility_class = HIGH

- Sample: **36** firings across **3** symbols (BTC_USDT, ETH_USDT, SOL_USDT)
- Win rate (favorable / N): **36.11%** vs baseline 13.85% (2.61x)
- Expectancy (mean forward return per firing): 0.32%
- Walk-forward: IS mean 55.56% · OOS mean 66.67% · robustness `OK` (3 windows)
- Complexity: 3 condition(s) — ⚠️ LOW_EVIDENCE_FOR_COMPLEXITY

**Checklist:** "IF ATR_percentage >= 3.0 AND trend = TREND_UP AND volatility_class = HIGH THEN historically P(favorable 6-bar move) = 36%, based on 36 instances across 3 symbols."

**Paste-ready payload** (`POST /api/v1/trading/strategies` body — NOT submitted by this script):

```json
{
  "id": "discovered_20",
  "name": "Discovered SHORT #20 (3 cond, n=36)",
  "direction": "SHORT",
  "timeframe": "4h",
  "conditions": [
    {
      "field": "ATR_percentage",
      "op": ">=",
      "value": 3.0
    },
    {
      "field": "trend",
      "op": "=",
      "value": "TREND_UP"
    },
    {
      "field": "volatility_class",
      "op": "=",
      "value": "HIGH"
    }
  ],
  "config": {}
}
```

## Rejected (sample)

688 of 858 candidates were rejected by at least one guard. 
Showing the 15 with the largest win-rate-over-baseline gap among rejects, for review:

| conditions | direction | N | symbols | win rate | reason(s) |
|---|---|---:|---:|---:|---|
| RSI < 30 AND ATR_percentage >= 3.0 AND volatility_percentile <= 10 | SHORT | 3 | 1 | 100.00% | sample size 3 < 30; fired on only 1 distinct symbol(s) < 3; walk-forward robustness = INSUFFICIENT_WINDOWS |
| RSI > 70 AND relative_volume >= 3.0 AND volatility_percentile <= 10 | SHORT | 3 | 3 | 100.00% | sample size 3 < 30; walk-forward robustness = INSUFFICIENT_WINDOWS |
| RSI > 70 AND trend = RANGE AND volatility_class = EXTREME | SHORT | 1 | 1 | 100.00% | sample size 1 < 30; fired on only 1 distinct symbol(s) < 3; walk-forward robustness = INSUFFICIENT_WINDOWS |
| relative_volume >= 3.0 AND ATR_percentage >= 3.0 AND trend = RANGE | SHORT | 1 | 1 | 100.00% | sample size 1 < 30; fired on only 1 distinct symbol(s) < 3; walk-forward robustness = INSUFFICIENT_WINDOWS |
| breakout_up = 1.0 AND trend = RANGE AND volatility_class = EXTREME | SHORT | 1 | 1 | 100.00% | sample size 1 < 30; fired on only 1 distinct symbol(s) < 3; walk-forward robustness = INSUFFICIENT_WINDOWS |
| RSI < 30 AND ATR_percentage >= 3.0 AND trend = RANGE | LONG | 17 | 2 | 82.35% | sample size 17 < 30; fired on only 2 distinct symbol(s) < 3 |
| ATR_percentage >= 3.0 AND breakdown = 1.0 AND trend = RANGE | LONG | 4 | 1 | 75.00% | sample size 4 < 30; fired on only 1 distinct symbol(s) < 3; walk-forward robustness = INSUFFICIENT_WINDOWS |
| RSI < 30 AND trend = TREND_UP AND volatility_class = LOW | SHORT | 4 | 2 | 75.00% | sample size 4 < 30; fired on only 2 distinct symbol(s) < 3; walk-forward robustness = INSUFFICIENT_WINDOWS |
| relative_volume >= 3.0 AND volatility_percentile <= 10 AND breakout_up = 1.0 | SHORT | 4 | 3 | 75.00% | sample size 4 < 30; walk-forward robustness = INSUFFICIENT_WINDOWS |
| ATR_percentage >= 3.0 AND breakdown = 1.0 AND volatility_class = LOW | LONG | 3 | 1 | 66.67% | sample size 3 < 30; fired on only 1 distinct symbol(s) < 3; walk-forward robustness = INSUFFICIENT_WINDOWS |
| relative_volume >= 3.0 AND volatility_percentile <= 10 AND trend = RANGE | SHORT | 3 | 3 | 66.67% | sample size 3 < 30; walk-forward robustness = INSUFFICIENT_WINDOWS |
| ATR_percentage >= 3.0 AND volatility_percentile <= 10 AND trend = TREND_UP | SHORT | 3 | 1 | 66.67% | sample size 3 < 30; fired on only 1 distinct symbol(s) < 3 |
| ATR_percentage >= 3.0 AND breakout_up = 1.0 AND volatility_class = EXTREME | SHORT | 3 | 1 | 66.67% | sample size 3 < 30; fired on only 1 distinct symbol(s) < 3; walk-forward robustness = INSUFFICIENT_WINDOWS |
| RSI > 70 AND relative_volume >= 3.0 AND volatility_class = HIGH | LONG | 8 | 3 | 62.50% | sample size 8 < 30; walk-forward robustness = INSUFFICIENT_WINDOWS |
| RSI > 70 AND relative_volume >= 3.0 AND trend = RANGE | SHORT | 12 | 3 | 58.33% | sample size 12 < 30 |

## How to re-run

```
python scripts/pattern_discovery.py --symbols BTC_USDT,ETH_USDT,SOL_USDT --timeframe 4h --lookback-days 365
```

