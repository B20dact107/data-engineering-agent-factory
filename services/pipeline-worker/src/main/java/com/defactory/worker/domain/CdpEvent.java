package com.defactory.worker.domain;

import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Objects;

public record CdpEvent(
        String eventId,
        String userId,
        String merchantId,
        EventType type,
        long amountMinor,
        String currency,
        Instant occurredAt
) {
    public CdpEvent {
        requireNonBlank(eventId, "event_id", 128);
        requireNonBlank(userId, "user_id", 128);
        requireNonBlank(merchantId, "merchant_id", 64);
        Objects.requireNonNull(type, "type must not be null");
        if (amountMinor < 0) {
            throw new EventValidationException("amount_minor must be >= 0");
        }
        if (currency == null || !currency.matches("^[A-Z]{3}$")) {
            throw new EventValidationException("currency must match ^[A-Z]{3}$");
        }
        Objects.requireNonNull(occurredAt, "occurred_at must not be null");
    }

    public Instant hourBucket() {
        return occurredAt.truncatedTo(ChronoUnit.HOURS);
    }

    private static void requireNonBlank(String value, String field, int maxLength) {
        if (value == null || value.isBlank()) {
            throw new EventValidationException(field + " must not be blank");
        }
        if (value.length() > maxLength) {
            throw new EventValidationException(field + " length exceeds " + maxLength);
        }
    }
}
