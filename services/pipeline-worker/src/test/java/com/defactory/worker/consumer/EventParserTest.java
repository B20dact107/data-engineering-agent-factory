package com.defactory.worker.consumer;

import com.defactory.worker.domain.CdpEvent;
import com.defactory.worker.domain.EventType;
import com.defactory.worker.domain.EventValidationException;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;

import java.time.Instant;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class EventParserTest {

    private final EventParser parser = new EventParser(new ObjectMapper());

    @Test
    void parsesValidPurchaseEvent() {
        String json = """
                {
                  "event_id": "evt-001",
                  "user_id": "usr-1",
                  "merchant_id": "mrc-42",
                  "type": "purchase",
                  "amount_minor": 150000,
                  "currency": "VND",
                  "occurred_at": "2026-12-26T04:15:30Z"
                }
                """;

        CdpEvent event = parser.parse(json);

        assertThat(event.eventId()).isEqualTo("evt-001");
        assertThat(event.type()).isEqualTo(EventType.PURCHASE);
        assertThat(event.amountMinor()).isEqualTo(150000L);
        assertThat(event.hourBucket()).isEqualTo(Instant.parse("2026-12-26T04:00:00Z"));
    }

    @Test
    void rejectsNegativeAmountAsPoisonMessage() {
        String json = """
                {
                  "event_id": "evt-bad",
                  "user_id": "usr-1",
                  "merchant_id": "mrc-42",
                  "type": "purchase",
                  "amount_minor": -10,
                  "currency": "VND",
                  "occurred_at": "2026-12-26T04:15:30Z"
                }
                """;

        assertThatThrownBy(() -> parser.parse(json))
                .isInstanceOf(EventValidationException.class)
                .hasMessageContaining("amount_minor");
    }

    @Test
    void rejectsUnexpectedFields() {
        String json = """
                {
                  "event_id": "evt-extra",
                  "user_id": "usr-1",
                  "merchant_id": "mrc-42",
                  "type": "view",
                  "amount_minor": 0,
                  "currency": "VND",
                  "occurred_at": "2026-12-26T04:15:30Z",
                  "extra": true
                }
                """;

        assertThatThrownBy(() -> parser.parse(json))
                .isInstanceOf(EventValidationException.class)
                .hasMessageContaining("unexpected field");
    }
}
