# Prompt: New Worker Task

> Reference: `docs/prompts/shared-context.md` for project structure and conventions.

## Task
Create a new background worker task in the Ourbit Intelligence backend.

## Instructions

1. **Worker location** — Add the task as a method on `IngestWorker` in `apps/api/app/workers/ingest.py`, or create a new worker class in `apps/api/app/workers/` if the task is domain-separated.

2. **Lifecycle pattern** — Follow the existing `cycle()` → `run()` loop pattern:
   ```python
   class MyWorker:
       def __init__(self, settings: Settings, client: OurbitClient):
           self.settings = settings
           self.client = client
           self._stop = asyncio.Event()
       
       def stop(self) -> None:
           self._stop.set()
       
       async def run(self) -> None:
           while not self._stop.is_set():
               try:
                   await self.cycle()
               except OurbitHttpError as exc:
                   delay = 15.0 if exc.status == 429 else 5.0
                   log.warning("worker error status=%s pause=%.0fs", exc.status, delay)
                   await asyncio.sleep(delay)
               except Exception:
                   log.exception("worker cycle failed")
                   await asyncio.sleep(5.0)
               try:
                   await asyncio.wait_for(self._stop.wait(), timeout=self.settings.some_interval)
               except asyncio.TimeoutError:
                   pass
       
       async def cycle(self) -> None:
           # actual work here
           pass
   ```

3. **Startup** — Register the worker in `main.py` lifespan:
   ```python
   task = asyncio.create_task(my_worker.run())
   ```
   Clean up in the `finally` block: `my_worker.stop()` and `task.cancel()`.

4. **Online scope** — Wrap Ourbit API calls in `online_scope()`.

5. **Persistence** — Use `Persistence` to write to Redis (`cache_intel`, `cache_trading`) and ClickHouse.

6. **Metrics** — Instrument with Prometheus counters/histograms from `observability/metrics.py`. Add new metrics if needed.

7. **Configuration** — Add interval/concurrency settings to `Settings` in `config.py`.

## Constraints
- Workers must be graceful — check `_stop` event, handle `asyncio.CancelledError`.
- Rate-limit Ourbit API calls — respect `ticker_poll_seconds`, handle 429 with backoff.
- Never block the event loop — all I/O must be `async`.
- Workers share `STORE` — update atomically via `STORE.put_*()` methods.

## Anti-Patterns
- `time.sleep()` instead of `asyncio.sleep()`
- Catching `Exception` without logging
- Hardcoding intervals instead of using `Settings`
- Running blocking CPU work in the event loop (use `asyncio.to_thread` if needed)
- Starting workers outside the lifespan manager
