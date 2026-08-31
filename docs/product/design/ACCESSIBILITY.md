# Accessibility

- `html lang="en"` already. Keep semantic `header`/`nav`/`main`/`table`.
- Keyboard: all `button`/`a`/`input`/`select` native-focusable. Do not `outline: none` without a replacement.
- Contrast: text on `--bg` / `--bg-elev`; muted labels are secondary. Do not put muted-on-muted.
- Labels: visible text on toolbar buttons; `aria-label` only when the visible label is truly redundant.
- **Never color-only:** RED ≠ loss by itself. Use `fmtMoney` signs, the word Loss, or `aria-label`.
- Charts: `role="img"` + `aria-label` where SVG sparks exist; canvas charts need a text summary nearby.
- Live regions: optional for polling errors; do not announce every tick.

Target: WCAG 2.2 AA for contrast and keyboard on new controls.
