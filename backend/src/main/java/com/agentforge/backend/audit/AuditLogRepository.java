package com.agentforge.backend.audit;

import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface AuditLogRepository extends JpaRepository<AuditLog, UUID> {

    Optional<AuditLog> findTopByOrderByOccurredAtDescEventIdDesc();

    List<AuditLog> findByActorIdOrderByOccurredAtDesc(UUID actorId, Pageable pageable);

    List<AuditLog> findAllByOrderByOccurredAtAsc();
}
