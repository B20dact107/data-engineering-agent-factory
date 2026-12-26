package com.defactory.worker.application;

import com.defactory.worker.domain.CdpEvent;
import com.defactory.worker.domain.EventType;
import com.defactory.worker.domain.OutboxEvent;
import org.junit.jupiter.api.Test;

import java.time.Instant;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class OutboxRelayUseCaseTest {

    @Test
    void doesNotMarkSentWhenSinkFails() {
        OutboxRepositoryPort repo = mock(OutboxRepositoryPort.class);
        EventFactSinkPort sink = mock(EventFactSinkPort.class);
        List<OutboxEvent> batch = List.of(new OutboxEvent(1L, "evt-1", "{}"));
        when(repo.fetchPending(100)).thenReturn(batch);
        doThrow(new IllegalStateException("ClickHouse down")).when(sink).writeBatch(batch);

        OutboxRelayUseCase useCase = new OutboxRelayUseCase(repo, sink);

        assertThatThrownBy(() -> useCase.relayBatch(100))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("ClickHouse down");
        verify(repo, never()).markSent(any());
    }

    @Test
    void marksSentOnlyAfterSinkSucceeds() {
        OutboxRepositoryPort repo = mock(OutboxRepositoryPort.class);
        EventFactSinkPort sink = mock(EventFactSinkPort.class);
        List<OutboxEvent> batch = List.of(
                new OutboxEvent(10L, "evt-10", "{}"),
                new OutboxEvent(11L, "evt-11", "{}")
        );
        when(repo.fetchPending(100)).thenReturn(batch);

        OutboxRelayUseCase useCase = new OutboxRelayUseCase(repo, sink);
        int relayed = useCase.relayBatch(100);

        assertThat(relayed).isEqualTo(2);
        verify(sink).writeBatch(batch);
        verify(repo).markSent(List.of(10L, 11L));
    }

    @Test
    void processEventDelegatesIdempotencyFlag() {
        EventLedgerPort ledger = mock(EventLedgerPort.class);
        CdpEvent event = new CdpEvent("evt-1", "usr-1", "mrc-1", EventType.CLICK, 0L, "VND", Instant.now());
        when(ledger.recordIdempotently(event, "{}")).thenReturn(false);

        ProcessEventUseCase useCase = new ProcessEventUseCase(ledger);
        assertThat(useCase.process(event, "{}")).isFalse();
    }
}
