CREATE DATABASE IF NOT EXISTS ourbit;

CREATE TABLE IF NOT EXISTS ourbit.ticker_snapshots
(
    ts DateTime64(3),
    symbol LowCardinality(String),
    last_price Float64,
    volume24 Float64,
    amount24 Float64,
    high24 Float64,
    low24 Float64,
    change24 Float64,
    funding Float64,
    hold_vol Float64
)
ENGINE = MergeTree
PARTITION BY toDate(ts)
ORDER BY (symbol, ts)
TTL toDate(ts) + INTERVAL 30 DAY;

CREATE TABLE IF NOT EXISTS ourbit.klines
(
    symbol LowCardinality(String),
    interval LowCardinality(String),
    ts DateTime,
    open Float64,
    high Float64,
    low Float64,
    close Float64,
    vol Float64,
    amount Float64
)
ENGINE = ReplacingMergeTree
PARTITION BY toDate(ts)
ORDER BY (symbol, interval, ts)
TTL toDate(ts) + INTERVAL 180 DAY;
