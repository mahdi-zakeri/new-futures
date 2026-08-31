# Product design system

Permanent UI/UX **product contract**. New features reuse this system; they do not fork a look.

Hub (read this first): [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md)

Page IA (routes vs engines): [docs/frontend/information-architecture.md](../../frontend/information-architecture.md)  
Implemented chart page: [docs/frontend/charts.md](../../frontend/charts.md)

## Index

| Doc | Use |
|-----|-----|
| [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) | How to build a UI feature |
| [UX_PRINCIPLES.md](UX_PRINCIPLES.md) | Signal over decoration, hierarchy, density |
| [VISUAL_LANGUAGE.md](VISUAL_LANGUAGE.md) | Calm, dense, professional analytics |
| [TYPOGRAPHY.md](TYPOGRAPHY.md) | IBM Plex Sans, type scale |
| [COLOR_SYSTEM.md](COLOR_SYSTEM.md) | Semantic tokens |
| [SPACING.md](SPACING.md) | Gaps, padding, shell |
| [COMPONENTS.md](COMPONENTS.md) | Primitives vs missing extractions |
| [CHARTS.md](CHARTS.md) | Chart types and trading analytics |
| [TABLES.md](TABLES.md) | Scan, align, disclose |
| [FORMS.md](FORMS.md) | Inputs, buttons |
| [FILTERS.md](FILTERS.md) | Toolbar + chips |
| [ALERTS.md](ALERTS.md) | Risk signals, not toasts |
| [INSIGHTS.md](INSIGHTS.md) | Observation + evidence |
| [DASHBOARDS.md](DASHBOARDS.md) | KPI + card composition |
| [RESPONSIVE.md](RESPONSIVE.md) | Desktop / tablet / mobile |
| [ACCESSIBILITY.md](ACCESSIBILITY.md) | Keyboard, contrast, not color-only |
| [ANIMATION.md](ANIMATION.md) | Almost none |
| [EMPTY_LOADING_ERROR.md](EMPTY_LOADING_ERROR.md) | Required states |
| [FINANCIAL_DATA_DISPLAY.md](FINANCIAL_DATA_DISPLAY.md) | PnL, R, %, precision |
| [TRADING_UX_RULES.md](TRADING_UX_RULES.md) | Intelligence ≠ execution |
| [FUTURE_FEATURE_GUIDE.md](FUTURE_FEATURE_GUIDE.md) | UX plan then code |
| [DESIGN_REVIEW_CHECKLIST.md](DESIGN_REVIEW_CHECKLIST.md) | Gate before merge |
| [DESIGN_DEBT.md](DESIGN_DEBT.md) | Known UI inconsistency |
| [decisions/](decisions/) | Design ADRs |

## Agents and skill

- UI/UX agent: `docs/prompts/agents/ui-ux.md`
- Specialists: `ui-architect.md`, `ux.md`, `visualization.md`, `accessibility.md`, `visual-qa.md`
- Cursor skill: `.cursor/skills/crypto-dashboard-ui/SKILL.md`

## Evolution

Intentional, documented, reusable, backward-compatible. See [FUTURE_FEATURE_GUIDE.md](FUTURE_FEATURE_GUIDE.md) § evolution.
