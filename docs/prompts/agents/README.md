# Agent roster

Pick **one** file. Do not load sibling agents.

| Agent | File | When |
|-------|------|------|
| Technical Lead | `tech-lead.md` | Priority, scope, which agent, working-memory |
| Architecture | `architecture.md` | Boundaries, ADRs, data flow |
| Backend | `backend.md` | FastAPI, STORE, ingest overlays |
| Database | `database.md` | PG / Redis / CH schemas |
| Monitoring | `monitoring.md` | Metrics, health, runbooks |
| Frontend | `frontend.md` | Next.js pages, client fetch |
| UI/UX | `ui-ux.md` | Design-system presentation (no math/API) |
| UI Architect | `ui-architect.md` | IA, composition, reuse |
| UX | `ux.md` | Flows, filters, disclosure |
| Visualization | `visualization.md` | Charts |
| Accessibility | `accessibility.md` | Keyboard, contrast, not color-only |
| Visual QA | `visual-qa.md` | Spacing, type, responsive |
| Performance | `performance.md` | Hot paths, ingest cycle, UI cost |
| Debugging | `debugging.md` | Incidents, 5xx, empty UI |
| Documentation | `documentation.md` | Docs/knowledge only |

Starter text for a new chat:

```
Role: docs/prompts/agents/{file}
Task: {one sentence}
Constraint: retrieval protocol; no execution writes; no LLM in strategies/risk.
```
