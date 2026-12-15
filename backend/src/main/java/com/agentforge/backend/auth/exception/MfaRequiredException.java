package com.agentforge.backend.auth.exception;

/** Password was correct but a valid second factor is required (or the one given was wrong). */
public class MfaRequiredException extends RuntimeException {

    private final boolean invalidCode;

    public MfaRequiredException(boolean invalidCode) {
        super(invalidCode ? "Invalid two-factor code." : "Two-factor code required.");
        this.invalidCode = invalidCode;
    }

    public boolean isInvalidCode() {
        return invalidCode;
    }
}
