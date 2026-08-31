# Rule builder (UI)

**Status:** PARTIALLY_IMPLEMENTED.

**UI:** `/strategies` — add rows of field / operator / value, POST to `/api/v1/trading/strategies`.

Preset fields in the form: RSI, relative_volume, ATR_percentage, trend, volume_class, volatility_class. Users can still type other feature names if the UI allows free text (verify in `strategies/page.tsx`: select list is the UX cap).

**Not present:** drag-and-drop groups, OR/NOT, per-condition timeframe, required vs optional flags beyond failing the AND.

Research `/research` has a similar one-predicate query for event studies — not the strategy catalog.
