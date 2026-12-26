package com.defactory.worker.analytics;

import com.defactory.worker.application.EventFactSinkPort;
import com.defactory.worker.config.AppProperties;
import com.defactory.worker.domain.OutboxEvent;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.stereotype.Component;

import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.time.temporal.ChronoUnit;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Single Writer for ClickHouse table: event_facts.
 * Uses ClickHouse HTTP JSONEachRow API to keep dependencies minimal and proxy cleanly via Toxiproxy.
 */
@Component
public class ClickHouseEventFactSink implements EventFactSinkPort {

    private static final DateTimeFormatter CH_DT64_FMT =
            DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss.SSS").withZone(ZoneOffset.UTC);
    private static final DateTimeFormatter CH_DT_FMT =
            DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss").withZone(ZoneOffset.UTC);

    private final HttpClient httpClient;
    private final ObjectMapper objectMapper;
    private final URI insertUri;
    private final Duration requestTimeout;
    private final String user;
    private final String password;

    public ClickHouseEventFactSink(AppProperties props, ObjectMapper objectMapper) {
        AppProperties.ClickHouseProps ch = props.clickhouse();
        this.requestTimeout = Duration.ofMillis(ch.requestTimeoutMs());
        this.httpClient = HttpClient.newBuilder()
                .connectTimeout(this.requestTimeout)
                .build();
        this.objectMapper = objectMapper;
        String query = "INSERT INTO " + ch.database() + ".event_facts FORMAT JSONEachRow";
        String encodedQuery = URLEncoder.encode(query, StandardCharsets.UTF_8);
        String baseUrl = ch.url().endsWith("/") ? ch.url().substring(0, ch.url().length() - 1) : ch.url();
        this.insertUri = URI.create(baseUrl + "/?query=" + encodedQuery);
        this.user = ch.user();
        this.password = ch.password();
    }

    @Override
    public void writeBatch(List<OutboxEvent> batch) {
        if (batch.isEmpty()) {
            return;
        }
        StringBuilder ndjson = new StringBuilder(batch.size() * 256);
        try {
            for (OutboxEvent item : batch) {
                JsonNode node = objectMapper.readTree(item.payloadJson());
                Instant occurredAt = Instant.parse(node.get("occurred_at").asText());
                Map<String, Object> row = new LinkedHashMap<>();
                row.put("event_id", node.get("event_id").asText());
                row.put("user_id", node.get("user_id").asText());
                row.put("merchant_id", node.get("merchant_id").asText());
                row.put("type", node.get("type").asText());
                row.put("amount_minor", node.get("amount_minor").longValue());
                row.put("currency", node.get("currency").asText());
                row.put("occurred_at", CH_DT64_FMT.format(occurredAt));
                row.put("hour_bucket", CH_DT_FMT.format(occurredAt.truncatedTo(ChronoUnit.HOURS)));
                ndjson.append(objectMapper.writeValueAsString(row)).append('\n');
            }

            HttpRequest request = HttpRequest.newBuilder(insertUri)
                    .timeout(requestTimeout)
                    .header("Content-Type", "application/json")
                    .header("X-ClickHouse-User", user)
                    .header("X-ClickHouse-Key", password)
                    .POST(HttpRequest.BodyPublishers.ofString(ndjson.toString(), StandardCharsets.UTF_8))
                    .build();

            HttpResponse<String> response = httpClient.send(request, HttpResponse.BodyHandlers.ofString());
            if (response.statusCode() < 200 || response.statusCode() >= 300) {
                throw new IllegalStateException(
                        "ClickHouse insert failed with HTTP " + response.statusCode() + ": " + response.body()
                );
            }
        } catch (IllegalStateException ex) {
            throw ex;
        } catch (Exception ex) {
            throw new IllegalStateException("failed to write batch to ClickHouse", ex);
        }
    }
}
