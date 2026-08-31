# Prompt: Writing Tests

> Reference: `docs/prompts/shared-context.md` for project structure and conventions.

## Task
Write tests for the Ourbit Intelligence backend.

## Instructions

1. **Test location** — Tests live alongside the code they test:
   - `apps/api/tests/` for project-level tests
   - Or colocate: `apps/api/app/trading/test_risk.py`

2. **Test framework** — Use `pytest` with `pytest-asyncio` for async tests:
   ```python
   import pytest
   
   def test_risk_validate():
       from app.trading.risk import RiskConfig, validate
       cfg = RiskConfig()
       # test logic...
   
   @pytest.mark.asyncio
   async def test_async_operation():
       # async test logic...
   ```

3. **Memory store for tests** — Set `MEMORY_STORE=true` to avoid external DB dependencies:
   ```python
   import os
   os.environ["MEMORY_STORE"] = "true"
   
   from app.storage.memory import STORE
   ```

4. **Test categories**:

   **Unit tests** (most important):
   - `trading/risk.py` — `validate()`, `geometry()`, `geometry_from_stop()`
   - `trading/strategies.py` — strategy evaluation functions
   - `analytics/engine.py` — feature extraction, scoring
   - `trading/signals.py` — `build_signal()`, status transitions
   - `trading/regime.py` — regime detection
   - `trading/sessions.py` — session logic

   **Integration tests**:
   - API endpoint tests with `httpx.AsyncClient`
   - Worker cycle tests with mocked Ourbit client
   - Redis persistence tests with real Redis or mocked

   **Contract tests**:
   - API response shape matches `IntelRow` type
   - Redis key format matches `persist.py` serialization

5. **Mocking** — Mock `OurbitClient` for isolation:
   ```python
   from unittest.mock import AsyncMock, MagicMock
   
   mock_client = AsyncMock(spec=OurbitClient)
   mock_client.tickers.return_value = [...]
   ```

6. **Fixtures** — Common test data:
   ```python
   @pytest.fixture
   def sample_ticker():
       return {
           "symbol": "BTC_USDT",
           "lastPrice": "50000.0",
           "volume24": "1000.0",
           "riseFallRate": "0.02",
           "fundingRate": "0.0001",
           "holdVol": "50000",
       }
   
   @pytest.fixture
   def risk_config():
       return RiskConfig()
   ```

7. **Run tests**:
   ```bash
   cd apps/api && pytest -q
   cd apps/api && pytest tests/test_risk.py -v
   ```

## Constraints
- Tests must pass with `MEMORY_STORE=true`
- Never require real exchange credentials in tests
- Never require real Redis/PostgreSQL in unit tests
- Test edge cases: empty data, zero values, negative values, boundary conditions
- Each test should be independent — no shared mutable state

## Anti-Patterns
- Tests that depend on external services
- Tests that modify `STORE` without cleanup
- Testing implementation details instead of behavior
- Using `print()` assertions instead of `assert`
- Skipping tests without a `pytest.mark.skip(reason=...)` annotation
- Tests longer than 50 lines — split into smaller test functions
