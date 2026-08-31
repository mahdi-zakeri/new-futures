# Animation

**Authority:** `DESIGN.md` motion tokens.

| Token | Value | Use |
|-------|-------|-----|
| `--duration-fast` | 100ms | Hover opacity, micro feedback |
| `--duration-base` | 200ms | Standard transitions |
| `--duration-slow` | 800ms | Rare long reveals |
| `--easing` | cubic-bezier(0.16, 1, 0.3, 1) | Snappy ease-out |

Default for analytics UI: **minimal motion**. Allowed: opacity/hover, chart cursor changes.

`prefers-reduced-motion`: force ≤50–100ms (implemented in `globals.css`).

Forbidden: layout thrash, shimmer libraries, confetti, animated number tickers, page fades.
