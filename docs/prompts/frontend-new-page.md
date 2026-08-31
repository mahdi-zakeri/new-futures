# Prompt: New Frontend Page

> Reference: `docs/prompts/shared-context.md` for project structure and conventions.

## Task
Create a new Next.js page in the Ourbit Intelligence frontend.

## Instructions

1. **Page location** — Create `apps/web/app/{route}/page.tsx` following the App Router convention. Each page is a single file.

2. **Data fetching** — Use the `api<T>(path)` function from `lib/api.ts`:
   ```typescript
   import { api, IntelRow } from "@/lib/api";
   
   const data = await api<{ items: IntelRow[]; updatedAt: number }>("/api/v1/markets");
   ```
   For real-time updates, use client-side fetch in a `useEffect` + polling, or connect to WebSocket endpoints (`/v1/intel/ws`, `/ws/markets`, `/ws/alerts`).

3. **Page structure**:
   ```typescript
   // apps/web/app/my-feature/page.tsx
   import { api } from "@/lib/api";
   
   export default async function MyFeaturePage() {
     // Server component for initial data
     const data = await api<{ items: any[] }>("/api/v1/my-endpoint");
     return (
       <main>
         <h1>My Feature</h1>
         {/* Use client components for interactivity */}
       </main>
     );
   }
   ```

4. **Styling** — Design system: `docs/product/design/DESIGN_SYSTEM.md`. Vanilla CSS in `globals.css` or existing classes. No Tailwind. Numbers: `lib/format.ts`. Loading/empty/error required. FEATURE UX PLAN before coding.

5. **Navigation** — Add a nav link in `apps/web/app/layout.tsx`:
   ```tsx
   <Link href="/my-feature">My Feature</Link>
   ```

6. **Shared components** — Reuse from `lib/`:
   - `table.tsx` — `RankTable`, `Bar`, `fmtPct`
   - `api.ts` — `api<T>()`, `IntelRow`, `Scores`, `ourbitExchangeUrl()`
   - `time.ts` — time formatting
   - `PriceChart.tsx` — candlestick charts
   - `candles.ts` — kline data
   - `indicators.ts` — technical indicators

7. **Loading states** — For client components with polling:
   ```typescript
   const [data, setData] = useState<T | null>(null);
   useEffect(() => {
     const load = async () => { setData(await api<T>("/api/v1/endpoint")); };
     load();
     const id = setInterval(load, 5000);
     return () => clearInterval(id);
   }, []);
   if (!data) return <main>Loading...</main>;
   ```

## Constraints
- **Never** call the Ourbit exchange API from the frontend — all data goes through the backend
- **Never** expose API keys, secrets, or exchange credentials in frontend code
- Pages are server components by default — only add `"use client"` when you need interactivity
- Use `credentials: "include"` (already in `api.ts`) for cookie auth
- Handle 401 by redirecting to `/login` (already handled in `api.ts`)

## Anti-Patterns
- Adding npm dependencies without checking `package.json` — keep the dependency footprint minimal
- Using external UI libraries (MUI, Chakra, etc.) — the project uses vanilla CSS
- Fetching data directly from external APIs in the frontend
- Creating pages without adding them to the nav bar
- Using `getServerSideProps` (Pages Router) instead of App Router conventions
