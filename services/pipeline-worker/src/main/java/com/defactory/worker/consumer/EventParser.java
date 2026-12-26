package com.defactory.worker.consumer;

import com.defactory.worker.domain.CdpEvent;
import com.defactory.worker.domain.EventType;
import com.defactory.worker.domain.EventValidationException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.stereotype.Component;

import java.time.Instant;
import java.time.format.DateTimeParseException;
import java.util.Set;

@Component
public class EventParser {

    private static final Set<String> ALLOWED_FIELDS = Set.of(
            "event_id", "user_id", "merchant_id", "type", "amount_minor", "currency", "occurred_at"
    );

    private final ObjectMapper objectMapper;

    public EventParser(ObjectMapper objectMapper) {
        this.objectMapper = objectMapper;
    }

    public CdpEvent parse(String rawJson) {
        if (rawJson == null || rawJson.isBlank()) {
            throw new EventValidationException("payload must not be blank");
        }
        JsonNode root;
        try {
            root = objectMapper.readTree(rawJson);
        } catch (Exception ex) {
            throw new EventValidationException("invalid JSON payload", ex);
        }
        if (!root.isObject()) {
            throw new EventValidationException("payload must be a JSON object");
        }
        root.fieldNames().forEachRemaining(field -> {
            if (!ALLOWED_FIELDS.contains(field)) {
                throw new EventValidationException("unexpected field: " + field);
            }
        });
        for (String required : ALLOWED_FIELDS) {
            if (!root.hasNonNull(required)) {
                throw new EventValidationException("missing required field: " + required);
            }
        }
        JsonNode amountNode = root.get("amount_minor");
        if (!amountNode.isIntegralNumber() || amountNode.isBoolean()) {
            throw new EventValidationException("amount_minor must be an integer");
        }
        String occurredAtRaw = requireText(root, "occurred_at");
        Instant occurredAt;
        try {
            occurredAt = Instant.parse(occurredAtRaw);
        } catch (DateTimeParseException ex) {
            throw new EventValidationException("occurred_at must be ISO-8601 UTC instant", ex);
        }
        return new CdpEvent(
                requireText(root, "event_id"),
                requireText(root, "user_id"),
                requireText(root, "merchant_id"),
                EventType.fromWireValue(requireText(root, "type")),
                amountNode.longValue(),
                requireText(root, "currency"),
                occurredAt
        );
    }

    private static String requireText(JsonNode root, String field) {
        JsonNode node = root.get(field);
        if (!node.isTextual()) {
            throw new EventValidationException(field + " must be a string");
        }
        return node.asText();
    }
}
