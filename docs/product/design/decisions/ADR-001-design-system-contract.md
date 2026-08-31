# ADR-001 — Design system is a product contract

**Date:** 2026-08-26  
**Status:** Accepted  

## Context

The web app is 30+ App Router pages sharing `globals.css` semantic classes, not a React component library. New features were at risk of each introducing a private look (inline hex, extra whitespace, new chart types).

## Problem

Without a written contract, UI fragments as the product grows. Agents also assumed Tailwind/Shadcn, which this repo does not use.

## Decision

`docs/product/design/` is the permanent UI/UX contract. Implementation stays CSS tokens + `lib/` modules. Semantic aliases `--color-*` added beside existing `--up`/`--down`. Formatters live in `lib/format.ts`. UI agents must not change financial/risk math or API contracts.

## Alternatives

- Adopt Tailwind/Shadcn: rejected (conventions.mdc, token cost, rewrite).
- Extract a full MetricCard kit immediately: rejected until 3× reuse; document mapping instead.

## Reason

Matches current visual language (dark, dense, hairline, teal/red/amber) and AI-OS “one fact, one file.”

## Impact

All new `apps/web` work. Existing pages migrate formatters opportunistically ([DESIGN_DEBT.md](../DESIGN_DEBT.md)).
