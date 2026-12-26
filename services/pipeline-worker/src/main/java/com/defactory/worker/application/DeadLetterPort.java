package com.defactory.worker.application;

public interface DeadLetterPort {
    void send(String rawPayload, String key, String reason, int attempts);
}
