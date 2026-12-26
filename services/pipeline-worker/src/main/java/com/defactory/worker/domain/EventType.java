package com.defactory.worker.domain;

public enum EventType {
    VIEW("view"),
    CLICK("click"),
    PURCHASE("purchase");

    private final String wireValue;

    EventType(String wireValue) {
        this.wireValue = wireValue;
    }

    public String wireValue() {
        return wireValue;
    }

    public static EventType fromWireValue(String value) {
        if (value == null) {
            throw new EventValidationException("type must not be null");
        }
        return switch (value) {
            case "view" -> VIEW;
            case "click" -> CLICK;
            case "purchase" -> PURCHASE;
            default -> throw new EventValidationException("unsupported event type: " + value);
        };
    }
}
