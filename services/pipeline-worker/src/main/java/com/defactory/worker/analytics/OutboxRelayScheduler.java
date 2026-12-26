package com.defactory.worker.analytics;

import com.defactory.worker.application.OutboxRelayUseCase;
import com.defactory.worker.config.AppProperties;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

@Component
public class OutboxRelayScheduler {

    private static final Logger log = LoggerFactory.getLogger(OutboxRelayScheduler.class);

    private final OutboxRelayUseCase outboxRelayUseCase;
    private final int batchSize;
    private final Counter relayedCounter;
    private final Counter relayErrorCounter;

    public OutboxRelayScheduler(
            OutboxRelayUseCase outboxRelayUseCase,
            AppProperties props,
            MeterRegistry meterRegistry
    ) {
        this.outboxRelayUseCase = outboxRelayUseCase;
        this.batchSize = props.outbox().batchSize();
        this.relayedCounter = meterRegistry.counter("defactory.outbox.relayed");
        this.relayErrorCounter = meterRegistry.counter("defactory.outbox.errors");
    }

    @Scheduled(fixedDelayString = "${defactory.outbox.poll-interval-ms:1000}")
    public void pollAndRelay() {
        try {
            int relayed = outboxRelayUseCase.relayBatch(batchSize);
            if (relayed > 0) {
                relayedCounter.increment(relayed);
            }
        } catch (Exception ex) {
            relayErrorCounter.increment();
            log.warn("Outbox relay batch failed; will retry on next tick: {}", ex.getMessage());
        }
    }
}
