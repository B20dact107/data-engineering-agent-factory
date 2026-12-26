package com.defactory.worker.application;

import com.defactory.worker.domain.CdpEvent;

public interface EventLedgerPort {
    /**
     * Atomically records event_id in processed_events and, only on first sight,
     * updates merchant_stats and enqueues outbox_events.
     *
     * @return true if this event was newly processed; false if it was a duplicate.
     */
    boolean recordIdempotently(CdpEvent event, String rawPayloadJson);
}
