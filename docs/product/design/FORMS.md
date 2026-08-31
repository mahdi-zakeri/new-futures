# Forms

Native `button`, `input`, `select` inherit font, `--chip` fill, `--line` border, 6px radius, 8px 10px padding.

- Primary action: `button.primary` or `a.primary` (accent fill, dark text `#04110e`).
- Login: `.login` max-width 360px.
- Labels: `.replay-field` pattern (uppercase 11px muted) for dense tools.
- Validation: `.err` under the field. Do not use alert severity chips for form errors.
- Do not add a form library. No modal forms unless a design ADR.
