package com.defactory.worker.ledger;

import com.defactory.worker.application.EventLedgerPort;
import com.defactory.worker.application.OutboxRepositoryPort;
import com.defactory.worker.domain.CdpEvent;
import com.defactory.worker.domain.OutboxEvent;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.annotation.Transactional;

import java.sql.Timestamp;
import java.time.Instant;
import java.util.Collections;
import java.util.List;

/**
 * Single Writer for PostgreSQL tables: processed_events, merchant_stats, outbox_events.
 */
@Repository
public class PostgresEventLedgerRepository implements EventLedgerPort, OutboxRepositoryPort {

    private static final String INSERT_PROCESSED_SQL = """
            INSERT INTO processed_events (event_id, processed_at)
            VALUES (?, ?)
            ON CONFLICT (event_id) DO NOTHING
            """;

    private static final String UPSERT_STATS_SQL = """
            INSERT INTO merchant_stats (merchant_id, hour_bucket, event_count, total_amount_minor, updated_at)
            VALUES (?, ?, 1, ?, NOW())
            ON CONFLICT (merchant_id, hour_bucket) DO UPDATE SET
                event_count        = merchant_stats.event_count + 1,
                total_amount_minor = merchant_stats.total_amount_minor + EXCLUDED.total_amount_minor,
                updated_at         = NOW()
            """;

    private static final String INSERT_OUTBOX_SQL = """
            INSERT INTO outbox_events (event_id, payload, status, created_at)
            VALUES (?, CAST(? AS jsonb), 'PENDING', NOW())
            """;

    private static final String SELECT_PENDING_SQL = """
            SELECT id, event_id, payload::text
            FROM outbox_events
            WHERE status = 'PENDING'
            ORDER BY id ASC
            LIMIT ?
            FOR UPDATE SKIP LOCKED
            """;

    private final JdbcTemplate jdbcTemplate;

    public PostgresEventLedgerRepository(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    @Override
    @Transactional
    public boolean recordIdempotently(CdpEvent event, String rawPayloadJson) {
        int inserted = jdbcTemplate.update(
                INSERT_PROCESSED_SQL,
                event.eventId(),
                Timestamp.from(Instant.now())
        );
        if (inserted == 0) {
            return false;
        }
        jdbcTemplate.update(
                UPSERT_STATS_SQL,
                event.merchantId(),
                Timestamp.from(event.hourBucket()),
                event.amountMinor()
        );
        jdbcTemplate.update(
                INSERT_OUTBOX_SQL,
                event.eventId(),
                rawPayloadJson
        );
        return true;
    }

    @Override
    @Transactional
    public List<OutboxEvent> fetchPending(int limit) {
        return jdbcTemplate.query(
                SELECT_PENDING_SQL,
                (rs, rowNum) -> new OutboxEvent(
                        rs.getLong("id"),
                        rs.getString("event_id"),
                        rs.getString("payload")
                ),
                limit
        );
    }

    @Override
    @Transactional
    public void markSent(List<Long> ids) {
        if (ids.isEmpty()) {
            return;
        }
        String placeholders = String.join(",", Collections.nCopies(ids.size(), "?"));
        String sql = "UPDATE outbox_events SET status = 'SENT', sent_at = NOW() WHERE id IN (" + placeholders + ")";
        jdbcTemplate.update(sql, ids.toArray());
    }
}
