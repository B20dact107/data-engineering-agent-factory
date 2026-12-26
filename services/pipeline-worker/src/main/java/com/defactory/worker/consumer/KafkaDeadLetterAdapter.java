package com.defactory.worker.consumer;

import com.defactory.worker.application.DeadLetterPort;
import com.defactory.worker.config.AppProperties;
import org.apache.kafka.clients.producer.ProducerRecord;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Component;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.concurrent.TimeUnit;

@Component
public class KafkaDeadLetterAdapter implements DeadLetterPort {

    private final KafkaTemplate<String, String> kafkaTemplate;
    private final String dlqTopic;

    public KafkaDeadLetterAdapter(KafkaTemplate<String, String> kafkaTemplate, AppProperties props) {
        this.kafkaTemplate = kafkaTemplate;
        this.dlqTopic = props.kafka().dlqTopic();
    }

    @Override
    public void send(String rawPayload, String key, String reason, int attempts) {
        ProducerRecord<String, String> record = new ProducerRecord<>(dlqTopic, key, rawPayload);
        record.headers().add("x-error-reason", safeBytes(reason));
        record.headers().add("x-retry-attempts", safeBytes(Integer.toString(attempts)));
        record.headers().add("x-failed-at", safeBytes(Instant.now().toString()));
        try {
            kafkaTemplate.send(record).get(5, TimeUnit.SECONDS);
        } catch (Exception ex) {
            throw new IllegalStateException("failed to publish message to DLQ topic " + dlqTopic, ex);
        }
    }

    private static byte[] safeBytes(String value) {
        return (value == null ? "" : value).getBytes(StandardCharsets.UTF_8);
    }
}
