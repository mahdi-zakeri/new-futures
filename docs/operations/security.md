# Security (operations)

**Status:** IMPLEMENTED for dashboard + key isolation.

- Cookie JWT (`ourbit_session`); `DASHBOARD_AUTH_REQUIRED`
- Ourbit and OpenRouter keys only on API/worker env, never Next public env
- `write_paths_denied` private order URLs
- AI tools cannot hit those paths
- Exchange `/positions` `/orders` are **reads**

**MISSING:** audit_log table writes; SSO; per-user RBAC beyond single dashboard user.

See [architecture/security.md](../architecture/security.md) and [docs/security.md](../security.md).
