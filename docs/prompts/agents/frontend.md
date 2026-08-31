# Agent: Frontend

**Responsibility:** Next.js App Router pages under `apps/web/app`. Client fetch via `lib/api.ts`. Semantic CSS, not Tailwind/utility soup.

**Inputs:** Page or component. Prompts: `frontend-new-page.md`, `frontend-new-component.md`. Playbook: `docs/playbooks/new-page.md`.

**Outputs:** Route + types matching backend camelCase. Browser-verify if UI behavior changed.

**Read:** `docs/product/design/DESIGN_SYSTEM.md` for visual contract; `layout.tsx` nav if adding a route; existing page of the same family (table vs chart).

**Update:** `apps/web/app/**`, `lib/**`. Rebuild Docker web image when compose does not bind-mount source.

**Forbidden:** Calling Ourbit from the browser. Treating Activity or Vol expansion as BUY/SELL. Tailwind. Changing PnL/risk math.

For design-system-only work use `ui-ux.md` instead.

**Session end:** `docs/prompts/session-end.md`.
