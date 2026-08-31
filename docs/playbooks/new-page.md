# Playbook: Adding a New Frontend Page

> Step-by-step for adding a new page to the Next.js frontend.

## Prerequisites

- Backend endpoint exists and returns data
- FEATURE UX PLAN written (`docs/product/design/FUTURE_FEATURE_GUIDE.md`)
- Page purpose is defined
- No routing conflict (check `apps/web/app/layout.tsx` nav links)

## Steps

### 0. Reuse the design system
Read `docs/product/design/DESIGN_SYSTEM.md`. Use `.kpi`, `.card`, `.toolbar`, `.err`, `lib/format.ts`, `lib/api.ts`. No Tailwind.

### 1. Create Page Component
**File**: `apps/web/app/<page-name>/page.tsx`

```tsx
"use client";

import { useEffect, useState } from "react";

export default function NewPage() {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/v1/trading/your-endpoint")
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then(setData)
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <p className="err">{error}</p>;
  if (!data) return <p>Loading…</p>;

  return (
    <main>
      <h1>New Page Title</h1>
      {/* Render data */}
    </main>
  );
}
```

### 2. Add Navigation Link
**File**: `apps/web/app/layout.tsx`

Add to the `<nav>` section (around line 19-47):
```tsx
<Link href="/new-page">New Page</Link>
```

Place it in the appropriate position within the nav group.

### 3. API URL Configuration

The frontend proxies API calls through Next.js server-side:
- `API_INTERNAL_URL` env var (default: `http://localhost:8000`)
- Docker: `http://api:8000` (service name)
- Next.js rewrites in `next.config.js` handle `/api/*` proxying

For client-side fetch, use relative URLs (`/api/v1/...`) — Next.js rewrites handle routing.

### 4. Styling

Follow existing patterns:
- Global CSS in `apps/web/app/globals.css`
- Use utility classes: `.error`, `.ok`, table styles
- No CSS modules or Tailwind — keep it simple with global classes

### 5. WebSocket Data (if real-time)

```tsx
useEffect(() => {
  const ws = new WebSocket(
    `${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/ws/markets`
  );
  ws.onmessage = (e) => {
    const msg = JSON.parse(e.data);
    if (msg.type === "markets") setData(msg.data);
  };
  return () => ws.close();
}, []);
```

### 6. Auth Check

All API calls include cookies automatically. If unauthenticated, the API returns 401. Handle this:

```tsx
useEffect(() => {
  fetch("/api/v1/auth/me")
    .then((r) => {
      if (r.status === 401) window.location.href = "/login";
    });
}, []);
```

## Common Patterns

### Table Display
```tsx
<table>
  <thead><tr><th>Symbol</th><th>Score</th></tr></thead>
  <tbody>
    {data.items.map((item: any) => (
      <tr key={item.symbol}>
        <td>{item.symbol}</td>
        <td>{item.scores?.overall}</td>
      </tr>
    ))}
  </tbody>
</table>
```

### Loading States
```tsx
if (!data) return <div className="loading">Loading...</div>;
if (data.items?.length === 0) return <div>No data</div>;
```

### Error Boundaries
```tsx
try {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return await r.json();
} catch (e) {
  setError(e instanceof Error ? e.message : "Unknown error");
  return null;
}
```

## Verification

```bash
cd apps/web && npm run build
```

## Last Updated

2026-08-26 | @mahdi
