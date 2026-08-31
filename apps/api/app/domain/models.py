from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class Ticker(BaseModel):
    symbol: str
    timestamp: int = 0
    last_price: float = 0.0
    volume_24h: float = 0.0
    amount_24h: float = 0.0
    price_change_24h: float = 0.0
    high_24h: float = 0.0
    low_24h: float = 0.0
    bid: float = 0.0
    ask: float = 0.0
    index_price: float = 0.0
    fair_price: float = 0.0
    funding_rate: float = 0.0
    open_interest: float = 0.0
    r7: float = 0.0
    r30: float = 0.0


class Candle(BaseModel):
    symbol: str
    interval: str
    time: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    amount: float = 0.0


class Trade(BaseModel):
    symbol: str
    price: float
    quantity: float
    side: str
    timestamp: int
    open_flag: int = 0
    self_trade: int = 0


class OrderBookLevel(BaseModel):
    price: float
    volume: float
    orders: int = 0


class OrderBook(BaseModel):
    symbol: str
    timestamp: int = 0
    version: int = 0
    bids: list[OrderBookLevel] = Field(default_factory=list)
    asks: list[OrderBookLevel] = Field(default_factory=list)
    spread_bps: float = 0.0
    mid: float = 0.0
    imbalance: float = 0.5


class FundingRate(BaseModel):
    symbol: str
    funding_rate: float
    max_funding_rate: float | None = None
    min_funding_rate: float | None = None
    collect_cycle: int | None = None
    next_settle_time: int | None = None
    timestamp: int = 0


def ticker_from_ourbit(raw: dict[str, Any]) -> Ticker:
    rr = raw.get("riseFallRates") or {}
    return Ticker(
        symbol=str(raw.get("symbol") or ""),
        timestamp=int(raw.get("timestamp") or 0),
        last_price=float(raw.get("lastPrice") or 0),
        volume_24h=float(raw.get("volume24") or 0),
        amount_24h=float(raw.get("amount24") or 0),
        price_change_24h=float(raw.get("riseFallRate") or 0),
        high_24h=float(raw.get("high24Price") or 0),
        low_24h=float(raw.get("lower24Price") or 0),
        bid=float(raw.get("bid1") or 0),
        ask=float(raw.get("ask1") or 0),
        index_price=float(raw.get("indexPrice") or 0),
        fair_price=float(raw.get("fairPrice") or 0),
        funding_rate=float(raw.get("fundingRate") or 0),
        open_interest=float(raw.get("holdVol") or 0),
        r7=float(rr.get("r7") or 0),
        r30=float(rr.get("r30") or 0),
    )


def trades_from_ourbit(symbol: str, raw: list[dict[str, Any]]) -> list[Trade]:
    out: list[Trade] = []
    for d in raw:
        side_code = int(d.get("T") or 0)
        out.append(
            Trade(
                symbol=symbol,
                price=float(d.get("p") or 0),
                quantity=float(d.get("v") or 0),
                side="buy" if side_code == 1 else "sell",
                timestamp=int(d.get("t") or 0),
                open_flag=int(d.get("O") or 0),
                self_trade=int(d.get("M") or 0),
            )
        )
    return out
