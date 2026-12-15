package com.agentforge.backend.deploytarget.dto;

import com.agentforge.backend.deploytarget.DeployTargetType;

import java.time.LocalDateTime;
import java.util.UUID;

/** Public view of a deploy target: never contains secrets. */
public record DeployTargetResponse(
        UUID id,
        UUID organizationId,
        String name,
        DeployTargetType type,
        String dockerHost,
        String publicHost,
        String registryUrl,
        String registryUsername,
        boolean hasRegistryCredentials,
        String createdBy,
        LocalDateTime createdAt
) {
}
