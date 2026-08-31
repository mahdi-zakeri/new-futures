# Replay APIs

Prefix `/api/v1/trading/replay`.

POST create; GET list; GET `{id}`, `state`, `events`, `trades`, `metrics`, `decision-traces`, `report`; POST `start|pause|resume|stop|step|run|reset`.

In-process; 404 after API restart.
