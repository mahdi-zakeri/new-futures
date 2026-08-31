# Loading, empty, error

Every new surface **must** define all three. No blank `main`.

| State | Pattern | Copy examples |
|-------|---------|----------------|
| Loading | Short text in `main` (or muted) | `Loading performance…` |
| Empty | Muted explanation of filters/period | `No trades found for this period.` |
| Error | `.err` + next step | `Unable to load trade analytics.` Live: mention keys / online policy |

Keep the **source toggle / nav** visible on error so the user can switch Paper vs Live.

Do not toast. Do not retry-loop in UI without backoff (polling pages already interval-fetch).
