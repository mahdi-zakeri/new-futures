# Dependency graph

```mermaid
flowchart TB
  MD[Market data Ourbit]
  MD --> Opp[Opportunity score_universe]
  MD --> Feat[compute_features]
  Feat --> Act[Activity score]
  Feat --> Reg[Regime / MTF / session]
  Opp --> Scan[Scanner UI]
  Act --> Board[Activity boards]
  Feat --> Rules[evaluate_all]
  Reg --> Rules
  Act -.->|optional keys| Rules
  Rules --> Sig[build_signal]
  Sig --> Risk[risk.validate]
  Risk --> Life[lifecycle]
  Life --> Paper[paper book]
  MD --> News[News ingest]
  News --> AI[AI sidecar]
  Sig --> AI
  AI -.->|stamp only| Life
```

Shared: features, evaluate_all, geometry.  
Not shared: backtest fills vs lifecycle; opportunity vs activity.
