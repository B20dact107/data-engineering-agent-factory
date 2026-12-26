package com.defactory.worker.application;

import com.defactory.worker.domain.CdpEvent;
import org.springframework.stereotype.Service;

@Service
public class ProcessEventUseCase {

    private final EventLedgerPort eventLedgerPort;

    public ProcessEventUseCase(EventLedgerPort eventLedgerPort) {
        this.eventLedgerPort = eventLedgerPort;
    }

    public boolean process(CdpEvent event, String rawPayloadJson) {
        return eventLedgerPort.recordIdempotently(event, rawPayloadJson);
    }
}
