# Security

- Secrets: `OURBIT_API_KEY`, `OURBIT_API_SECRET`, `SESSION_SECRET`, `DASHBOARD_PASSWORD` — backend/env only.
- Frontend never receives Ourbit secrets. Account calls are FastAPI → Ourbit.
- Adapter hard-denies all Postman trading mutation paths.
- Prefer an Ourbit key with **read** permissions and IP bind.
- Audit table `audit_log` is provisioned; do not write secrets into `detail`.
- Mask keys as `abcd…wxyz` in process logs (`mask_key`).
- Production: TLS terminator, Secure cookies, rotate `SESSION_SECRET`, set a strong dashboard password, keep `DASHBOARD_AUTH_REQUIRED=true`.
