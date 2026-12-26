package com.defactory.worker.consumer;

import com.defactory.worker.application.DeadLetterPort;
import com.defactory.worker.application.ProcessEventUseCase;
import com.defactory.worker.domain.CdpEvent;
import com.defactory.worker.domain.EventValidationException;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.core.instrument.Timer;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.support.Acknowledgment;
import org.springframework.stereotype.Component;

import java.time.Duration;
import java.time.Instant;

@Component
public class KafkaEventConsumer {

    private final EventParser eventParser;
    private final ProcessEventUseCase processEventUseCase;
    private final DeadLetterPort deadLetterPort;
    private final Counter processedCounter;
    private final Counter duplicateCounter;
    private final Counter dlqCounter;
    private final Timer e2eLatencyTimer;

    public KafkaEventConsumer(
            EventParser eventParser,
            ProcessEventUseCase processEventUseCase,
            DeadLetterPort deadLetterPort,
            MeterRegistry meterRegistry
    ) {
        this.eventParser = eventParser;
        this.processEventUseCase = processEventUseCase;
        this.deadLetterPort = deadLetterPort;
        this.processedCounter = meterRegistry.counter("defactory.events.processed");
        this.duplicateCounter = meterRegistry.counter("defactory.events.duplicate");
        this.dlqCounter = meterRegistry.counter("defactory.events.dlq");
        this.e2eLatencyTimer = Timer.builder("defactory.events.e2e.latency")
                .publishPercentiles(0.5, 0.95, 0.99)
                .register(meterRegistry);
    }

    @KafkaListener(
            topics = "${defactory.kafka.raw-topic:events.raw}",
            containerFactory = "kafkaListenerContainerFactory"
    )
    public void onMessage(ConsumerRecord<String, String> record, Acknowledgment acknowledgment) {
        String rawPayload = record.value();
        CdpEvent event;
        try {
            event = eventParser.parse(rawPayload);
        } catch (EventValidationException ex) {
            deadLetterPort.send(rawPayload, record.key(), ex.getMessage(), 0);
            dlqCounter.increment();
            acknowledgment.acknowledge();
            return;
        }

        // Transient exceptions bubble out to DefaultErrorHandler (backoff retry + DLQ),
        // so offset is NEVER committed before PostgreSQL commits the ledger transaction.
        boolean newlyProcessed = processEventUseCase.process(event, rawPayload);
        if (newlyProcessed) {
            processedCounter.increment();
            Duration latency = Duration.between(event.occurredAt(), Instant.now());
            if (!latency.isNegative()) {
                e2eLatencyTimer.record(latency);
            }
        } else {
            duplicateCounter.increment();
        }
        acknowledgment.acknowledge();
    }
}
