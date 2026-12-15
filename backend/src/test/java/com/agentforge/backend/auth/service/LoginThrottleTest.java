package com.agentforge.backend.auth.service;

import com.agentforge.backend.common.exception.TooManyRequestsException;
import org.junit.jupiter.api.Test;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class LoginThrottleTest {

    /** A clock the test can move forward. */
    private static final class TestClock extends Clock {
        private Instant now = Instant.parse("2026-01-01T00:00:00Z");

        void advance(Duration d) {
            now = now.plus(d);
        }

        @Override
        public ZoneId getZone() {
            return ZoneOffset.UTC;
        }

        @Override
        public Clock withZone(ZoneId zone) {
            return this;
        }

        @Override
        public Instant instant() {
            return now;
        }
    }

    private final TestClock clock = new TestClock();
    private final LoginThrottle throttle = new LoginThrottle(3, Duration.ofMinutes(15), Duration.ofMinutes(10), clock);

    @Test
    void locksAfterTooManyFailuresAndReportsRetryAfter() {
        throttle.recordFailure("asha@example.com");
        throttle.recordFailure("asha@example.com");
        assertDoesNotThrow(() -> throttle.check("asha@example.com"));

        throttle.recordFailure("asha@example.com");
        TooManyRequestsException ex = assertThrows(TooManyRequestsException.class, () -> throttle.check("asha@example.com"));
        assertTrue(ex.getMessage().contains("10 minutes"), ex.getMessage());
        assertEquals(600, ex.getRetryAfterSeconds());
    }

    @Test
    void lockIsPerEmailAndIgnoresCaseAndSpaces() {
        for (int i = 0; i < 3; i++) {
            throttle.recordFailure("Asha@Example.com ");
        }
        assertThrows(TooManyRequestsException.class, () -> throttle.check("asha@example.com"));
        assertDoesNotThrow(() -> throttle.check("ravi@example.com"));
    }

    @Test
    void lockExpires() {
        for (int i = 0; i < 3; i++) {
            throttle.recordFailure("asha@example.com");
        }
        clock.advance(Duration.ofMinutes(10).plusSeconds(1));
        assertDoesNotThrow(() -> throttle.check("asha@example.com"));
        // the count starts again after a lock ends
        throttle.recordFailure("asha@example.com");
        assertDoesNotThrow(() -> throttle.check("asha@example.com"));
    }

    @Test
    void failuresOutsideTheWindowDoNotAddUp() {
        throttle.recordFailure("asha@example.com");
        throttle.recordFailure("asha@example.com");
        clock.advance(Duration.ofMinutes(16));
        throttle.recordFailure("asha@example.com");
        assertDoesNotThrow(() -> throttle.check("asha@example.com"));
    }

    @Test
    void successfulSignInClearsFailures() {
        throttle.recordFailure("asha@example.com");
        throttle.recordFailure("asha@example.com");
        throttle.reset("asha@example.com");
        throttle.recordFailure("asha@example.com");
        assertDoesNotThrow(() -> throttle.check("asha@example.com"));
    }
}
