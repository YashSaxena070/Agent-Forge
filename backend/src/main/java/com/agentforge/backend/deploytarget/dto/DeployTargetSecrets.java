package com.agentforge.backend.deploytarget.dto;

/** Encrypted-at-rest part of a deploy target. */
public record DeployTargetSecrets(
        String tlsCaCert,
        String tlsClientCert,
        String tlsClientKey,
        String registryPassword
) {
}
