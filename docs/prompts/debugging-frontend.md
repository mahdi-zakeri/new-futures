# Prompt: Debugging Frontend Issues

> Reference: `docs/prompts/shared-context.md` for project structure and conventions.

## Task
Diagnose and fix a frontend issue in the Ourbit Intelligence Next.js application.

## Instructions

1. **Identify the issue** — Categorize:
   - **Data not showing**: API error, wrong endpoint, auth redirect
   - **Stale data**: polling interval, WebSocket disconnect
   - **Layout/rendering**: CSS issue, component tree error
   - **Performance**: slow initial load, excessive re-renders

2. **Check the data path**:
   - Frontend calls `api<T>(path)` in `lib/api.ts`
   - `api()` sends `credentials: "include"` for cookie auth
   - 401 → redirects to `/login`
   - Backend returns `{ items: [...], updatedAt: ... }` pattern
   - Check browser Network tab for the actual response

3. **Check the API contract** — Compare frontend types with backend response:
   - `IntelRow` type in `lib/api.ts` vs actual API response
   - Backend route in `api/v1.py` or `api/trading.py`
   - `STORE.rankings()` or `STORE.snapshot()` output shape

4. **Common issues**:
   - **Auth redirect loop**: cookie not set, `session_secret` mismatch, `session_cookie_secure` wrong for dev
   - **Empty data**: `STORE` not hydrated (check `persist.hydrate_store()` is called), `memory_store` mode
   - **CORS error**: `cors_origins` in `Settings` must match frontend origin
   - **WebSocket disconnect**: auth cookie not sent to WS endpoint
   - **Type mismatch**: backend response shape changed, frontend type not updated

5. **Debugging tools**:
   - Browser DevTools Network tab — check request/response
   - Browser DevTools Console — check for React errors
   - `next build` for TypeScript compilation errors
   - Check `api.ts` redirect behavior (401 → `/login`)
   - Check WebSocket connection in Network tab (WS tab)

6. **Fix patterns**:
   - **Type mismatch**: update `IntelRow` or other types in `lib/api.ts`
   - **Missing data**: check backend endpoint, verify `STORE` has data
   - **CSS issue**: add/modify styles in `globals.css`, use existing patterns
   - **Auth issue**: check cookie settings, `Settings` values

## Constraints
- Never hardcode API keys or exchange URLs in frontend code
- Never call Ourbit APIs directly from the frontend
- Keep all API calls through `lib/api.ts` for consistent auth handling
- Don't add npm packages without checking `package.json` first

## Anti-Patterns
- Using `window.location` for auth instead of `api.ts` redirect
- Fetching data with raw `fetch()` instead of `api<T>()`
- Ignoring TypeScript errors during `next build`
- Adding global CSS overrides that break other pages
- Using `console.log` for debugging (use React DevTools instead)
