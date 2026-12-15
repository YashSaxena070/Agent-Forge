package com.agentforge.backend.audit;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.time.temporal.ChronoUnit;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;

/**
 * Tamper-evident audit trail. Every event's SHA-256 hash covers its content and the previous
 * event's hash, so deleting or editing a row breaks the chain ({@link #verifyChain()}).
 * Auditing must never break the business operation, so failures are logged, not thrown.
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class AuditService {

    private final AuditLogRepository repository;
    private final ObjectMapper objectMapper;

    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public synchronized void record(
            String eventType,
            String action,
            String outcome,
            UUID actorId,
            String actorIp,
            String resourceType,
            UUID resourceId,
            Map<String, ?> details
    ) {
        try {
            String previous = repository.findTopByOrderByOccurredAtDescEventIdDesc()
                    .map(AuditLog::getEventHash)
                    .orElse(null);
            AuditLog entry = AuditLog.builder()
                    .eventId(UUID.randomUUID())
                    .eventType(eventType)
                    .severity("FAILURE".equals(outcome) ? "WARNING" : "INFO")
                    .occurredAt(OffsetDateTime.now(ZoneOffset.UTC).truncatedTo(ChronoUnit.MICROS))
                    .actorId(actorId)
                    .actorIp(actorIp)
                    .resourceType(resourceType)
                    .resourceId(resourceId)
                    .action(action)
                    .outcome(outcome)
                    .details(toJson(details))
                    .previousHash(previous)
                    .build();
            entry.setEventHash(hash(entry));
            repository.save(entry);
        } catch (Exception e) {
            log.error("Failed to write audit event {} {}", eventType, action, e);
        }
    }

    public void success(String eventType, String action, UUID actorId, String ip, String resourceType, UUID resourceId) {
        record(eventType, action, "SUCCESS", actorId, ip, resourceType, resourceId, Map.of());
    }

    public void failure(String eventType, String action, UUID actorId, String ip, Map<String, ?> details) {
        record(eventType, action, "FAILURE", actorId, ip, null, null, details);
    }

    /** Recomputes the whole chain; returns true when no record was altered or removed. */
    @Transactional(readOnly = true)
    public boolean verifyChain() {
        String previous = null;
        for (AuditLog entry : repository.findAllByOrderByOccurredAtAsc()) {
            if (!Objects.equals(previous, entry.getPreviousHash()) || !hash(entry).equals(entry.getEventHash())) {
                return false;
            }
            previous = entry.getEventHash();
        }
        return true;
    }

    private String toJson(Map<String, ?> details) throws JsonProcessingException {
        return objectMapper.writeValueAsString(details == null ? Map.of() : details);
    }

    static String hash(AuditLog e) {
        String data = String.join("|", List.of(
                String.valueOf(e.getEventId()),
                String.valueOf(e.getEventType()),
                String.valueOf(e.getOccurredAt().toInstant()),
                String.valueOf(e.getActorId()),
                String.valueOf(e.getResourceType()),
                String.valueOf(e.getResourceId()),
                String.valueOf(e.getAction()),
                String.valueOf(e.getOutcome()),
                String.valueOf(e.getDetails()),
                String.valueOf(e.getPreviousHash())
        ));
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(data.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(digest);
        } catch (Exception ex) {
            throw new IllegalStateException(ex);
        }
    }
}
