package com.defactory.worker.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "defactory")
public record AppProperties(
        KafkaProps kafka,
        OutboxProps outbox,
        ClickHouseProps clickhouse
) {
    public record KafkaProps(
            String rawTopic,
            String dlqTopic,
            int maxRetries,
            long initialBackoffMs,
            long maxBackoffMs
    ) {}

    public record OutboxProps(
            int batchSize,
            long pollIntervalMs
    ) {}

    public record ClickHouseProps(
            String url,
            String database,
            String user,
            String password,
            int requestTimeoutMs
    ) {}
}
