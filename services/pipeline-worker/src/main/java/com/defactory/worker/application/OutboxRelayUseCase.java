package com.defactory.worker.application;

import com.defactory.worker.domain.OutboxEvent;
import org.springframework.stereotype.Service;

import java.util.List;

@Service
public class OutboxRelayUseCase {

    private final OutboxRepositoryPort outboxRepository;
    private final EventFactSinkPort eventFactSink;

    public OutboxRelayUseCase(OutboxRepositoryPort outboxRepository, EventFactSinkPort eventFactSink) {
        this.outboxRepository = outboxRepository;
        this.eventFactSink = eventFactSink;
    }

    /**
     * Publishes pending outbox rows to ClickHouse and marks them SENT only after
     * the sink confirms persistence. If crash occurs between writeBatch and markSent,
     * ClickHouse ReplacingMergeTree deduplicates on retry.
     */
    public int relayBatch(int batchSize) {
        List<OutboxEvent> pending = outboxRepository.fetchPending(batchSize);
        if (pending.isEmpty()) {
            return 0;
        }
        eventFactSink.writeBatch(pending);
        List<Long> ids = pending.stream().map(OutboxEvent::id).toList();
        outboxRepository.markSent(ids);
        return ids.size();
    }
}
