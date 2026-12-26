-- PostgreSQL transactional ledger schema (Single Writer: pipeline-worker.ledger)

CREATE TABLE IF NOT EXISTS processed_events
(
    event_id     VARCHAR(128) PRIMARY KEY,
    processed_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS merchant_stats
(
    merchant_id        VARCHAR(64) NOT NULL,
    hour_bucket        TIMESTAMPTZ NOT NULL,
    event_count        BIGINT      NOT NULL DEFAULT 0,
    total_amount_minor BIGINT      NOT NULL DEFAULT 0,
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (merchant_id, hour_bucket)
);

CREATE TABLE IF NOT EXISTS outbox_events
(
    id          BIGSERIAL PRIMARY KEY,
    event_id    VARCHAR(128) NOT NULL UNIQUE,
    payload     JSONB        NOT NULL,
    status      VARCHAR(16)  NOT NULL DEFAULT 'PENDING',
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    sent_at     TIMESTAMPTZ  NULL,
    CONSTRAINT chk_outbox_status CHECK (status IN ('PENDING', 'SENT'))
);

CREATE INDEX IF NOT EXISTS idx_outbox_events_pending
    ON outbox_events (id)
    WHERE status = 'PENDING';
