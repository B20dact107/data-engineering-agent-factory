CREATE DATABASE IF NOT EXISTS defactory;

CREATE TABLE IF NOT EXISTS defactory.event_facts
(
    event_id     String,
    user_id      String,
    merchant_id  String,
    type         LowCardinality(String),
    amount_minor Int64,
    currency     LowCardinality(String),
    occurred_at  DateTime64(3, 'UTC'),
    hour_bucket  DateTime('UTC'),
    ingested_at  DateTime64(3, 'UTC') DEFAULT now64(3)
)
ENGINE = ReplacingMergeTree(ingested_at)
PARTITION BY toYYYYMM(hour_bucket)
ORDER BY (merchant_id, hour_bucket, event_id);

CREATE VIEW IF NOT EXISTS defactory.hourly_stats AS
SELECT
    merchant_id,
    hour_bucket,
    count() AS event_count,
    sum(amount_minor) AS total_amount_minor
FROM defactory.event_facts FINAL
GROUP BY merchant_id, hour_bucket;
