package com.agentforge.backend.common.exception;

/** The request conflicts with the current state (duplicate name, already enabled, ...). Mapped to 409. */
public class ConflictException extends RuntimeException {

    public ConflictException(String message) {
        super(message);
    }
}
