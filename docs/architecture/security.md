# Security

See also `docs/security.md`.

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as FastAPI
  participant O as Ourbit
  B->>A: POST /v1/auth/login
  A-->>B: httpOnly cookie
  B->>A: GET /api/v1/positions
  A->>O: signed GET private (backend only)
  O-->>A: JSON
  A-->>B: JSON without secrets
```

- CSRF: SameSite=lax cookie, JSON POST, no cookie on cross-site form.
- Secrets never in Next.js `NEXT_PUBLIC_*`.
- Write paths hard-denied in adapter.
- Masked key logs only.
