package com.defactory.worker.consumer;

import com.defactory.worker.application.DeadLetterPort;
import com.defactory.worker.config.AppProperties;
import com.defactory.worker.domain.EventValidationException;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.kafka.config.ConcurrentKafkaListenerContainerFactory;
import org.springframework.kafka.core.ConsumerFactory;
import org.springframework.kafka.listener.ContainerProperties;
import org.springframework.kafka.listener.DefaultErrorHandler;
import org.springframework.kafka.support.ExponentialBackOffWithMaxRetries;

import java.util.concurrent.ThreadLocalRandom;

@Configuration
public class KafkaConsumerConfig {

    @Bean
    public DefaultErrorHandler kafkaErrorHandler(DeadLetterPort deadLetterPort, AppProperties props) {
        int maxRetries = props.kafka().maxRetries();
        long initial = props.kafka().initialBackoffMs();
        long max = props.kafka().maxBackoffMs();

        ExponentialBackOffWithMaxRetries backOff = new ExponentialBackOffWithMaxRetries(maxRetries) {
            @Override
            public long getInitialInterval() {
                long jitter = ThreadLocalRandom.current().nextLong(0, Math.max(1L, initial / 4));
                return super.getInitialInterval() + jitter;
            }
        };
        backOff.setInitialInterval(initial);
        backOff.setMultiplier(2.0);
        backOff.setMaxInterval(max);

        DefaultErrorHandler handler = new DefaultErrorHandler((record, ex) -> {
            String reason = ex.getMessage() == null ? ex.getClass().getSimpleName() : ex.getMessage();
            deadLetterPort.send(
                    String.valueOf(record.value()),
                    record.key() == null ? null : String.valueOf(record.key()),
                    reason,
                    maxRetries
            );
        }, backOff);

        handler.addNotRetryableExceptions(EventValidationException.class);
        return handler;
    }

    @Bean
    public ConcurrentKafkaListenerContainerFactory<String, String> kafkaListenerContainerFactory(
            ConsumerFactory<String, String> consumerFactory,
            DefaultErrorHandler kafkaErrorHandler
    ) {
        ConcurrentKafkaListenerContainerFactory<String, String> factory =
                new ConcurrentKafkaListenerContainerFactory<>();
        factory.setConsumerFactory(consumerFactory);
        factory.getContainerProperties().setAckMode(ContainerProperties.AckMode.MANUAL_IMMEDIATE);
        factory.setCommonErrorHandler(kafkaErrorHandler);
        return factory;
    }
}
