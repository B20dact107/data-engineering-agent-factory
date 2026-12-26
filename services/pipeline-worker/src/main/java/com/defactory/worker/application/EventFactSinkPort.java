package com.defactory.worker.application;

import com.defactory.worker.domain.OutboxEvent;

import java.util.List;

public interface EventFactSinkPort {
    void writeBatch(List<OutboxEvent> batch);
}
