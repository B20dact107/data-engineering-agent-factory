package com.defactory.worker.application;

import com.defactory.worker.domain.OutboxEvent;

import java.util.List;

public interface OutboxRepositoryPort {
    List<OutboxEvent> fetchPending(int limit);

    void markSent(List<Long> ids);
}
