import pytest

from app.config import Settings
from app.workers.ingest import IngestWorker


class _FakeClient:
    def __init__(self):
        self.kline_calls: set[str] = set()
        self.depth_calls: set[str] = set()
        self.deals_calls: set[str] = set()

    async def kline(self, symbol: str, interval: str):
        self.kline_calls.add(symbol)
        return {}

    async def depth(self, symbol: str, limit: int = 20):
        self.depth_calls.add(symbol)
        return {}

    async def deals(self, symbol: str, limit: int = 50):
        self.deals_calls.add(symbol)
        return []


def _ranked(n_rank: int = 3) -> list[dict]:
    rows = []
    for i in range(6):
        sym = f"SYM{i}_USDT"
        rows.append(
            {
                "symbol": sym,
                "amount24h": 0.0,
                "flags": {"unusualVol": i == 5},
            }
        )
    return rows


@pytest.mark.asyncio
async def test_enrich_klines_gate_disabled_matches_current_behavior():
    settings = Settings(memory_store=True, kline_top_n=2, symbol_admission_gate_enabled=False)
    client = _FakeClient()
    worker = IngestWorker(settings, client)
    ranked = _ranked()

    await worker.enrich_klines(ranked)

    assert client.kline_calls == {"SYM0_USDT", "SYM1_USDT", "SYM5_USDT"}


@pytest.mark.asyncio
async def test_enrich_micro_gate_disabled_matches_current_behavior():
    settings = Settings(memory_store=True, depth_top_n=2, symbol_admission_gate_enabled=False)
    client = _FakeClient()
    worker = IngestWorker(settings, client)
    ranked = _ranked()

    await worker.enrich_micro(ranked)

    assert client.depth_calls == {"SYM0_USDT", "SYM1_USDT"}


@pytest.mark.asyncio
async def test_enrich_micro_gate_enabled_adds_unusual_vol_and_threshold_symbols():
    from app.storage.memory import STORE

    settings = Settings(
        memory_store=True,
        depth_top_n=2,
        kline_top_n=0,
        symbol_admission_gate_enabled=True,
        symbol_admission_volume_entry_usd=1_000.0,
    )
    client = _FakeClient()
    worker = IngestWorker(settings, client)
    ranked = _ranked()
    ranked[3]["amount24h"] = 5_000.0

    worker._update_symbol_admission(ranked, now=0.0)
    await worker.enrich_micro(ranked)

    assert client.depth_calls == {"SYM0_USDT", "SYM1_USDT", "SYM5_USDT", "SYM3_USDT"}
    STORE.symbol_admission.clear()
