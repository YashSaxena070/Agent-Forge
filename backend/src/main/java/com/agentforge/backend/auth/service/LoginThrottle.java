package com.agentforge.backend.auth.service;

import com.agentforge.backend.common.exception.TooManyRequestsException;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Locale;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Slows down password guessing: after {@code maxFailures} wrong passwords for one email within
 * {@code window}, sign-in for that email is refused for {@code lockout}, even with the right password.
 *
 * <p>Keyed by email (known or not, so the 429 does not reveal which accounts exist). Not keyed by IP:
 * behind the web front end every request comes from the same address, so an IP limit would let one
 * attacker lock out everybody. State is in memory, which fits the single-instance deployment.
 */
@Component
public class LoginThrottle {

    private static final int MAX_TRACKED = 50_000;

    private final int maxFailures;
    private final Duration window;
    private final Duration lockout;
    private final Clock clock;
    private final ConcurrentHashMap<String, Bucket> buckets = new ConcurrentHashMap<>();

    @Autowired
    public LoginThrottle(
            @Value("${auth.login.max-failures:10}") int maxFailures,
            @Value("${auth.login.window-minutes:15}") int windowMinutes,
            @Value("${auth.login.lockout-minutes:15}") int lockoutMinutes) {
        this(maxFailures, Duration.ofMinutes(windowMinutes), Duration.ofMinutes(lockoutMinutes), Clock.systemUTC());
    }

    LoginThrottle(int maxFailures, Duration window, Duration lockout, Clock clock) {
        this.maxFailures = Math.max(1, maxFailures);
        this.window = window;
        this.lockout = lockout;
        this.clock = clock;
    }

    /** Throws {@link TooManyRequestsException} while the email is locked. */
    public void check(String email) {
        Bucket b = buckets.get(key(email));
        if (b == null) {
            return;
        }
        Instant now = clock.instant();
        synchronized (b) {
            if (b.lockedUntil != null && now.isBefore(b.lockedUntil)) {
                Duration remaining = Duration.between(now, b.lockedUntil);
                long seconds = remaining.toSeconds() + (remaining.toNanosPart() > 0 ? 1 : 0);
                long minutes = Math.max(1, (seconds + 59) / 60);
                throw new TooManyRequestsException(
                        "Too many failed sign-in attempts. Try again in " + minutes + (minutes == 1 ? " minute." : " minutes."),
                        seconds);
            }
        }
    }

    public void recordFailure(String email) {
        Instant now = clock.instant();
        if (buckets.size() > MAX_TRACKED) {
            evictExpired(now);
        }
        Bucket b = buckets.computeIfAbsent(key(email), k -> new Bucket(now));
        synchronized (b) {
            if (b.lockedUntil != null && !now.isBefore(b.lockedUntil)) {
                b.lockedUntil = null;
                b.failures = 0;
                b.windowStart = now;
            }
            if (Duration.between(b.windowStart, now).compareTo(window) > 0) {
                b.failures = 0;
                b.windowStart = now;
            }
            b.failures++;
            if (b.failures >= maxFailures) {
                b.lockedUntil = now.plus(lockout);
                b.failures = 0;
                b.windowStart = now;
            }
        }
    }

    public void reset(String email) {
        buckets.remove(key(email));
    }

    private void evictExpired(Instant now) {
        buckets.entrySet().removeIf(e -> {
            Bucket b = e.getValue();
            synchronized (b) {
                boolean lockOver = b.lockedUntil == null || !now.isBefore(b.lockedUntil);
                return lockOver && Duration.between(b.windowStart, now).compareTo(window) > 0;
            }
        });
    }

    private static String key(String email) {
        return email == null ? "" : email.trim().toLowerCase(Locale.ROOT);
    }

    private static final class Bucket {
        int failures;
        Instant windowStart;
        Instant lockedUntil;

        Bucket(Instant now) {
            this.windowStart = now;
        }
    }
}
