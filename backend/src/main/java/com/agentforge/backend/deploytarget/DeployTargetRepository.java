package com.agentforge.backend.deploytarget;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface DeployTargetRepository extends JpaRepository<DeployTarget, UUID> {

    List<DeployTarget> findByOrganization_IdOrderByCreatedAtDesc(UUID organizationId);

    Optional<DeployTarget> findByIdAndOrganization_Id(UUID id, UUID organizationId);

    boolean existsByOrganization_IdAndNameIgnoreCase(UUID organizationId, String name);
}
