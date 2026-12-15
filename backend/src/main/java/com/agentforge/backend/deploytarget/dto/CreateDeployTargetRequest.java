package com.agentforge.backend.deploytarget.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

public record CreateDeployTargetRequest(

        @NotBlank @Size(min = 2, max = 100)
        String name,

        @NotBlank
        @Pattern(regexp = "^tcp://[A-Za-z0-9.-]+:\\d{2,5}$", message = "Use the form tcp://host:2376")
        String dockerHost,

        @Size(max = 255)
        String publicHost,

        @NotBlank @Size(max = 20_000)
        String tlsCaCert,

        @NotBlank @Size(max = 20_000)
        String tlsClientCert,

        @NotBlank @Size(max = 20_000)
        String tlsClientKey,

        @Size(max = 255)
        String registryUrl,

        @Size(max = 255)
        String registryUsername,

        @Size(max = 1000)
        String registryPassword
) {
}
