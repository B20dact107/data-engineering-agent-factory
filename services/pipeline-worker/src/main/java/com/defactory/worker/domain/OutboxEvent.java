package com.defactory.worker.domain;

public record OutboxEvent(
        long id,
        String eventId,
        String payloadJson
) {}
