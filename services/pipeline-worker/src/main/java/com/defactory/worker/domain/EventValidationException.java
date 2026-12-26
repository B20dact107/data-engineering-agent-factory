package com.defactory.worker.domain;

/**
 * Thrown for non-retryable poison messages that must be routed directly to events.dlq.
 */
public class EventValidationException extends RuntimeException {
    public EventValidationException(String message) {
        super(message);
    }

    public EventValidationException(String message, Throwable cause) {
        super(message, cause);
    }
}
