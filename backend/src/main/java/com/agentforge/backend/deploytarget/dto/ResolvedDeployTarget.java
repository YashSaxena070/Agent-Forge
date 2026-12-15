package com.agentforge.backend.deploytarget.dto;

import com.agentforge.backend.deploytarget.DeployTargetType;

import java.util.UUID;

/** Decrypted target, returned only to the agent engine over the internal API. */
public record ResolvedDeployTarget(
        UUID id,
        String name,
        DeployTargetType type,
        String dockerHost,
        String publicHost,
        String tlsCaCert,
        String tlsClientCert,
        String tlsClientKey,
        String registryUrl,
        String registryUsername,
        String registryPassword
) {
}
