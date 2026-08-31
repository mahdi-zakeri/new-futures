# Domain Model — Trading Data Decision Maker

**Status: Current Working Domain Model.** Shared vocabulary and product/architecture direction for future feature discussions.

It is **not**: a finalized technical architecture, a finalized database schema, a finalized API contract, a finalized trading-strategy taxonomy, or a mandate to implement every concept below now. It may evolve as the product is validated. Every section is tagged:

| Tag | Meaning |
|-----|---------|
| **[IMPLEMENTED]** | Exists in code today, matches [`capabilities.md`](capabilities.md) |
| **[CONCEPTUAL]** | Domain Model vocabulary only; no code claim |
| **[FUTURE]** | Explicit direction, not scheduled |

This document sits alongside [`overview.md`](overview.md), [`terminology.md`](terminology.md), [`capabilities.md`](capabilities.md), and [`roadmap.md`](roadmap.md). Terminology here **extends** `terminology.md`; where the two could be read as conflicting, the disambiguation table in §16 (Terminology) below is authoritative and `terminology.md` should be read together with it.

See also [`docs/ai/PROJECT_BRAIN.md`](../ai/PROJECT_BRAIN.md) §4–§5, an AI-agent-facing document that independently describes the same six-category taxonomy with added per-category evidence/risk/"character" framing and the Prediction-vs-Surfing distinction. That file and this one were written separately and are logged as a known duplication in `PROJECT_BRAIN.md`'s Known Conflicts section — this document (§3, product SSOT) is the one to treat as canonical for the taxonomy's definition and code-mapping.

---

## 1. Core product concept

**[CONCEPTUAL]** Ourbit Intelligence is a **Trading Data Decision Maker**. Its purpose is to transform market data into structured trading opportunities, risk-aware analysis, and decision support:

```
Market Understanding → Opportunity Detection → Risk Analysis → Decision Support
```

It should not be conceptually reduced to a Trading Dashboard, a Signal Generator, a Prediction Engine, or an Indicator Platform. Those are individual components of it (the dashboard is a view; `evaluate_all` is a signal generator; regime tags are indicators) — none of them is the whole product. `overview.md` already states this partially ("not a price-prediction product"); this section generalizes it into a positive definition rather than only a list of exclusions.

## 2. Core decision model

**[CONCEPTUAL]**, mapped onto the **[IMPLEMENTED]** pipeline from `terminology.md`:

```
Market Data                    [IMPLEMENTED]
    ↓
Data Analysis (Features)       [IMPLEMENTED]  compute_features
    ↓
Market State / Market Regime   [IMPLEMENTED]  app/trading/regime.py
    ↓
Opportunity Detection          [CONCEPTUAL — see §16 disambiguation vs. score_universe]
    ↓
Opportunity Type               [CONCEPTUAL — taxonomy in §3]
    ↓
Evidence / Confidence          [PARTIAL — flow has score+confidence; taxonomy-wide evidence model is CONCEPTUAL]
    ↓
Risk Analysis                  [IMPLEMENTED]  risk.geometry / risk.validate
    ↓
Decision Support                [IMPLEMENTED — signal, not autonomous execution]
```

Do not read this as a claim that "Opportunity Detection" or "Opportunity Type" exist as a distinct module today. The current implementation reaches Decision Support via `Market Data → Features → Market State → Rules → Strategy → Signal → Validation → Risk → Paper position` (`terminology.md`, `docs/README.md`). The Domain Model's contribution is naming the layer between Market State and Strategy — *what kind of opportunity is being acted on* — which today lives implicitly inside each strategy's rules rather than as an explicit, inspectable classification.

## 3. Opportunity taxonomy

**[CONCEPTUAL].** Current working, **foundational** taxonomy for **Opportunity Type** — six categories, official domain terminology as of this document. Conceptual, not a final enum, not a code contract (see §12 on extensibility). Each entry lists the current strategy/feature it is closest to today, if any.

| # | Opportunity Type | Definition | Examples | Closest current code |
|---|---|---|---|---|
| 1 | **Prediction** | Identify potential future market movement before the main movement has clearly started. Expressed as probability/opportunity, never a guaranteed prediction. | Potential future volume expansion, potential price expansion, potential directional movement, potential breakout, early accumulation/distribution | `vol_expansion` engine (regime-change-vs-raw-vol) is the closest partial analogue; no probability/horizon model exists ([MISSING] per `docs/prediction/overview.md`) |
| 2 | **Momentum / Surfing** | A market movement has already started; the opportunity is to participate in the continuation of that movement. | Momentum continuation, breakout continuation, pullback entry during a trend, trend-following opportunity | `momentum_breakout_long/short`, `mtf_trend_continuation` strategies [IMPLEMENTED] |
| 3 | **Event Reaction** | Opportunity created by a significant market event or sudden change in market conditions. | Sudden volume expansion, liquidation event, sharp market move, funding shock, Open Interest shock, major external event | Partial: news intelligence + `vol_expansion` react to sudden change; liquidation feed is `NOT_SUPPORTED`; no unified "event" object |
| 4 | **Mean Reversion** | An asset has moved significantly away from its normal/reference state and conditions suggest a potential reversion. | Extreme deviation, overextension, extreme funding, extreme volatility, statistical deviation | `mean_reversion` strategy [IMPLEMENTED] |
| 5 | **Relative Value / Arbitrage** | Opportunity created by an abnormal relative valuation or pricing relationship between assets, exchanges, markets, or related instruments. | Cross-exchange price difference, pair relationship deviation, relative strength/weakness, basis or spread anomaly | None. Single-venue (Ourbit futures) only; no cross-exchange or spot-vs-futures basis path (`multi-exchange` is [MISSING] per `capital-flow/overview.md`) |
| 6 | **Capital Rotation** | Opportunity created by observable movement of capital, liquidity, or market participation from one asset, sector, narrative, or market segment to another. | BTC → ETH, large caps → mid caps, sector rotation, narrative rotation, liquidity migration | None cross-asset. **Do not confuse with the existing single-asset "Capital Flow" intelligence** — see disambiguation in §16. |

## 4. Opportunity Type vs. Strategy

**[CONCEPTUAL]**, consistent with and extending `terminology.md`'s existing Strategy row. Do not mix these concepts.

- **Opportunity Type answers:** "what kind of market opportunity are we detecting?"
- **Strategy answers:** "how do we trade that opportunity?" — a named bundle of rules + config (existing definition, unchanged).
- One Opportunity Type can have multiple Strategies:

| Opportunity Type | Possible Strategies |
|---|---|
| Momentum / Surfing | Breakout continuation (`momentum_breakout_long/short`, implemented) · Pullback entry (not yet in catalog) · Trend following (`mtf_trend_continuation`, implemented) |
| Mean Reversion | Statistical mean reversion (`mean_reversion`, implemented) · Bollinger Band reversion (not yet in catalog) · VWAP reversion (not yet in catalog) |

## 5. Opportunity is not a trade signal

**[CONCEPTUAL]**, consistent with and extending `terminology.md`'s existing Signal row.

An Opportunity means: *"conditions indicate a potentially actionable market situation."* It does **not** automatically mean *"open a position now."*

- **Opportunity Detection ≠ Trade Execution.** The decision layer must additionally consider: Evidence, Confidence, Market Regime, liquidity, Risk, position constraints, entry conditions, invalidation conditions, expected reward/risk, and existing exposure — all already modeled today via `risk.validate` / `risk.geometry` and the signal lifecycle.
- **Prediction ≠ Guarantee.** Predictions (Opportunity Type #1) must be represented as probabilistic, never deterministic. This is stricter than, and consistent with, the existing hard rule in `docs/prediction/prediction-vs-signal.md`: "Do not show LLM prose as a probability of profit." If Prediction is ever implemented, it must remain a distinct object from Signal, with horizon, inputs, and out-of-sample accuracy, per `docs/prediction/overview.md` — it does not replace `risk.validate`.
- **Risk Analysis ≠ Decision.** Risk Analysis (`risk.validate` / `risk.geometry`) produces an allow/deny and a size. Decision Support is the layer that acts on that output together with Evidence, Confidence, and Market State — risk clearing does not by itself constitute the decision.

## 6. Market State / Market Regime

**[IMPLEMENTED]** for the categories already in `docs/market/market-regime.md` (`TREND_UP`, `TREND_DOWN`, `RANGE`, `HIGH_VOLATILITY`, `LOW_VOLATILITY`, `BREAKOUT`, `BREAKDOWN`, `MOMENTUM_UP/DOWN`, `VOLUME_ANOMALY`, `REVERSAL/RANGING`, `UNKNOWN`; `ACCUMULATION/DISTRIBUTION` is `MISSING`).

Market State / Regime is higher-level context: it determines which Opportunity Types are more likely to be relevant or reliable at a given time (e.g. Mean Reversion is more relevant in `RANGE` / `LOW_VOLATILITY`; Momentum/Surfing is more relevant in `TREND_UP` / `TREND_DOWN` / `BREAKOUT`). This is a conceptual weighting, not an implemented gate — no code today restricts which strategies may fire in which regime beyond each strategy's own rules.

```
Market State → Opportunity Detection → Opportunity Type → Strategy → Risk → Decision
```

`Risk-On` / `Risk-Off` are cited in this Domain Model only as an **[FUTURE]** example category (portfolio/macro-level regime, not per-symbol) — they are not implemented and are not a commitment to add them. Do not treat any regime list, existing or example, as final or as something to implement now.

## 7. Worked example

**[CONCEPTUAL] — illustrative only. Do not implement this example as a feature.**

A low-volume coin shows: increasing Open Interest, increasing relative volume, price compression, increasing market participation, sector strength.

| Layer | Value |
|---|---|
| Market State | Low Volatility / Compression |
| Opportunity Type | Prediction |
| Opportunity | Potential volume + price expansion |
| Evidence | OI increasing, RVOL increasing, price range compressing, participation increasing, sector strength |
| Confidence | Not yet quantified in this example — would require a defined scoring method before use |
| Risk | Low liquidity / high volatility-on-expansion risk |
| Decision | Monitor / wait for confirmation — not an entry |

This walks the full §2 pipeline end to end for one concrete case. It is not a specification for a "compression scanner" feature — building one would still need to go through the §13 Future Feature Contract.

## 8. Future feature contract

**[CONCEPTUAL] design rule — not a framework to build.** Every future trading-related feature **must** explicitly identify, before implementation:

1. Opportunity Type(s) (§3)
2. Market State / Regime dependency (§6)
3. Required data
4. Detection logic
5. Evidence
6. Confidence / probability, if applicable
7. Risk considerations
8. Invalidation conditions
9. Decision output
10. Whether it is: Prediction, Detection, Confirmation, Monitoring, or Decision Support

Conceptual template:

```
Feature
    ↓
Opportunity Type
    ↓
Required Data
    ↓
Market Context
    ↓
Detection Logic
    ↓
Evidence
    ↓
Confidence
    ↓
Risk
    ↓
Decision Support
```

Use this as a checklist in a proposal or PR description, not as a schema, class, or validator to build.

## 9. Data-driven principle

**[CONCEPTUAL] core product philosophy.** The system should not collect or analyze data merely because the data is available. Data should exist because it contributes to at least one of: Opportunity Detection, Market State Detection, Risk Analysis, Decision Quality, Validation, Backtesting, or Monitoring. This should guide future data architecture and feature development — it is a filter for "should we build this," not a retrofit requirement for existing modules. (This is the trading-domain framing of the same principle; storage-tier and retention mechanics are covered separately in `docs/data/retention.md` and `docs/data/dataset-versioning.md` — this document does not restate or change those.)

## 10. Architectural relationship

**[CONCEPTUAL] — diagram only, not an instruction to implement this module boundary.**

```
                    MARKET DATA
                         │
                         ▼
                 DATA / FEATURE LAYER
                         │
                         ▼
                  MARKET STATE ENGINE
                         │
                         ▼
              OPPORTUNITY DETECTION
                         │
          ┌──────────────┼──────────────┐
          │              │              │
     Prediction      Momentum       Event Reaction
     / Expansion     / Surfing
          │              │
          ├──────────────┼──────────────┤
          │              │              │
    Mean Reversion   Relative Value   Capital Rotation
          │
          ▼
                OPPORTUNITY OBJECT
                         │
                         ▼
                    RISK ANALYSIS
                         │
                         ▼
                  DECISION SUPPORT
                         │
                         ▼
                 OPTIONAL EXECUTION
```

The six branches are the taxonomy in §3, not six parallel code paths. "Optional Execution" reflects that this app denies live order placement today (`write_paths_denied`) — Decision Support terminates the flow in production; execution is a future, explicitly separate, product decision ("Live execution (explicit new product; today forbidden)" — `capabilities.md` FUTURE list).

## 11. Terminology rules

Use these exact terms consistently: Trading Data Decision Maker · Market State · Market Regime · Opportunity Detection · Opportunity Type · Prediction · Momentum / Surfing · Event Reaction · Mean Reversion · Relative Value / Arbitrage · Capital Rotation · Risk Analysis · Decision Support · Strategy.

**Do not use interchangeably:** Opportunity ≠ Signal · Opportunity ≠ Strategy · Prediction ≠ Guarantee · Market State ≠ Opportunity Type · Risk Analysis ≠ Decision.

This list adds to, and does not replace, `terminology.md`. See §16 for the full new-terms list and the disambiguation table for terms that collide with existing usage.

## 12. Future extensibility

**[CONCEPTUAL].** The six Opportunity Types in §3 are the current **foundational** taxonomy, not a closed list. The architecture must remain extensible so future Opportunity Types can be added without redefining the entire domain model (e.g. by adding a row to the §3 table and, if applicable, a disambiguation entry in §16 — not by restructuring §1–§2). Do not add speculative Opportunity Types now; a new type should be added only when a real detection method or product need for it exists.

## 13. Data lifecycle model

**[CONCEPTUAL]**, generalizing the **[IMPLEMENTED]** decision already recorded in [ADR-002](../adr/002-data-storage-strategy.md) (Redis / ClickHouse / PostgreSQL by access pattern). This section does not change ADR-002; it names the general principle ADR-002 is one instance of, and adds an explicit third tier (Ephemeral) for job-scoped data that ADR-002 doesn't name directly (e.g. in-memory `STORE` during a backtest run). Retention mechanics and TTL policy remain owned by `docs/data/retention.md`; this section only supplies the vocabulary.

```
                    DATA
                     │
          ┌──────────┼──────────┐
          │          │          │
     Persistent    Cached    Ephemeral
          │          │          │
       Long-term  Short-term  Temporary
          │          │          │
         DB      Redis/Cache  Job Storage
```

| Tier | Definition | Current mapping |
|---|---|---|
| **Persistent** | Retention has sufficient long-term value | PostgreSQL (signals, strategies, backtests, AI audit — schema exists, mostly non-blocking / partial per `capabilities.md`); ClickHouse (`ticker_snapshots`) |
| **Cached** | Frequently accessed and/or expensive to fetch, no permanent-retention requirement | Redis `intel:universe` / `intel:trading`, TTL 300s |
| **Ephemeral** | Needed temporarily for one operation, job, analysis, or computation | In-memory `STORE` during live/replay/backtest run; not currently named as a tier anywhere else in the docs |

## 14. Data lifecycle diagram

```
                   DATA REQUEST / USE CASE
                           │
                           ▼
                    Required Data
                           │
                ┌──────────┼──────────┐
                │          │          │
             Persistent   Cached   Ephemeral
                │          │          │
                DB       Redis       Job
                │          │          │
                └──────────┼──────────┘
                           ▼
                        Consumer
                           │
                           ▼
                 Retain / Expire based
                   on expected value
```

## 15. Domain model diagram

```
                     MARKET DATA
                          │
                          ▼
                   DATA ANALYSIS
                          │
                          ▼
                MARKET STATE / REGIME
                          │
                          ▼
               OPPORTUNITY DETECTION
                          │
             ┌────────────┼────────────┐
             │            │            │
        Prediction     Momentum     Event Reaction
        / Expansion    / Surfing
             │            │
             ├────────────┼────────────┤
             │            │            │
      Mean Reversion  Relative Value  Capital Rotation
             │
             ▼
                    OPPORTUNITY
                          │
                          ▼
                    RISK ANALYSIS
                          │
                          ▼
                  DECISION SUPPORT
```

Conceptual only — the same taxonomy as §10's Architectural Relationship diagram, shown without the Optional Execution stage for parity with the original data-flow framing.

## 16. Terminology

**New terms introduced by this document:** Trading Data Decision Maker, Opportunity Detection, Opportunity Type, Prediction (as an Opportunity Type — see disambiguation below), Momentum / Surfing, Event Reaction, Mean Reversion (as an Opportunity Type; the strategy of the same name already exists), Relative Value / Arbitrage, Capital Rotation, Persistent Data, Cached Data, Ephemeral Data.

### Disambiguation: terms this document reuses with a different scope than existing docs

| Term | `terminology.md` / existing meaning | This document's meaning | Resolution |
|---|---|---|---|
| **Opportunity** | Cross-sectional 0–100 attractiveness score from `score_universe`, an [IMPLEMENTED] ranking metric ("Opportunity / overall") | A conceptual layer name ("Opportunity Detection") and a classification ("Opportunity Type") sitting above any single score | Keep `score_universe`'s output named **Opportunity Score** when precision matters. Use **Opportunity Type** (never bare "Opportunity") for the §3 taxonomy. The existing Opportunity Score could in principle become one *input* to Opportunity Detection later; it is not renamed or replaced by this document. |
| **Prediction** | `docs/prediction/overview.md`: status MISSING/unused — `IntelligenceProvider.predict()` returns `None`; explicitly not a product object today | An Opportunity Type category (§3.1): pre-movement, probabilistic opportunity | No conflict in substance (both insist prediction is probabilistic, never a guarantee, never a `risk.validate` substitute), but the same word now names two things: an unused code method and a taxonomy category. When precision matters, say **Opportunity Type: Prediction** for the taxonomy sense and **`IntelligenceProvider.predict()`** for the code sense. |
| **Capital Flow** vs. **Capital Rotation** | Capital Flow (`intelligence/capital-flow/overview.md`): [IMPLEMENTED], single-asset participation/positioning hypothesis from price/volume/OI/funding/tape | Capital Rotation (§3.6): [CONCEPTUAL], cross-asset/sector/narrative movement of capital | Different concepts, similar names. Capital Flow does not imply, measure, or detect Capital Rotation today. Do not merge them without an explicit decision. |
| **Mean Reversion** | `mean_reversion` [IMPLEMENTED] strategy in the catalog | Opportunity Type (§3.4) | Consistent, not conflicting — the existing strategy is one instance of a strategy addressing this Opportunity Type. No rename needed. |

## 17. Document status

This is the **Current Working Domain Model**: a shared vocabulary, a product/architecture direction, and a framework for future feature discussions. It is **not** a finalized technical architecture, database schema, API contract, or trading-strategy taxonomy, and it is not a requirement to immediately implement every concept above. It may evolve as the product is validated — treat disagreements with it as an update to this file, not as a reason to route around it silently.

No new classes, database entities, enums, APIs, services, frameworks, configuration, or code abstractions are introduced by this document.
