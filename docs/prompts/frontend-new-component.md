# Prompt: New Frontend Component

> Reference: `docs/prompts/shared-context.md` for project structure and conventions.

## Task
Create a new reusable React component for the Ourbit Intelligence frontend.

## Instructions

1. **Component location** — Place in `apps/web/lib/` for shared components, or colocate with the page if page-specific.

2. **Component patterns** — Follow existing conventions:
   - Client components: start with `"use client"` directive
   - Server components: no directive (default)
   - Props: define with `type` or `interface`, destructure in function signature
   - Use `React.FC` only if type inference is needed; prefer plain function signatures

3. **Example component**:
   ```tsx
   "use client";
   
   import { IntelRow, Scores } from "@/lib/api";
   
   type ScoreBarProps = {
     label: string;
     value: number;
     max?: number;
   };
   
   export function ScoreBar({ label, value, max = 100 }: ScoreBarProps) {
     const pct = Math.min(100, (value / max) * 100);
     return (
       <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
         <span style={{ width: 80 }}>{label}</span>
         <span className="bar">
           <i style={{ width: `${pct}%` }} />
         </span>
         <span>{value.toFixed(1)}</span>
       </div>
     );
   }
   ```

4. **Styling** — Use vanilla CSS or inline styles. Reuse existing classes:
   - `.bar`, `.bar.hot` — horizontal bars (from `lib/table.tsx`)
   - Table styles from existing pages
   - Add new classes to `globals.css` when needed

5. **Shared type imports** — Import from `lib/api.ts`:
   - `IntelRow`, `Scores` for market data
   - `ourbitExchangeUrl()` for exchange links

6. **Data flow** — Components receive data as props. Data fetching happens in pages or parent components. Do not fetch data inside leaf components.

## Constraints
- Keep components pure — no side effects in render
- Use `React.memo()` only if profiling shows a performance issue
- Never import from `app/` directory (that's for pages only) — use `lib/`
- Handle null/undefined data gracefully since API responses may be partial

## Anti-Patterns
- Adding new npm packages for simple UI elements (use HTML + CSS)
- Using `any` types — use proper interfaces or inline types
- Creating deeply nested component trees — keep flat when possible
- Fetching data in components that should only render props
- Inline styles for complex animations — use CSS classes instead
