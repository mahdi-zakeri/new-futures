# Alerts

Alerts are **risk/monitoring signals**, not toast spam or form errors.

## Severity

`INFO` | `WARNING` | `HIGH` | `CRITICAL`

Map to chips + class: HIGH/CRITICAL → `.down`; WARNING → `.warn` if present; INFO → muted chip. Backend already uses these strings on performance alerts.

## Each alert states

What happened? Current value? Threshold / expected? Why it matters? When? Status (`ACTIVE`)? Sample size? Recommended investigation (not “place order”).

## Anti-spam

Deduplicate `(kind, symbol|NONE)`. Cooldown on backend. UI: one row per active kind; do not blink.

Do not create a new visual (gradient banners, bells) per feature. Reuse list-in-`.card` + chip, or `.banner` for page-level online-data gates only.
