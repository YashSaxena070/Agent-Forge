package com.agentforge.backend.security.jwt;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * JWT settings. Tokens are signed with RS256 so that other services (the agent engine)
 * can verify them with the public key published at /api/v1/auth/.well-known/jwks.json.
 *
 * @param privateKey PKCS#8 PEM ("-----BEGIN PRIVATE KEY-----"). Empty = ephemeral key (dev only).
 * @param publicKey  X.509 PEM ("-----BEGIN PUBLIC KEY-----"). Required when privateKey is set.
 * @param keyDir     Optional directory where a generated key pair is persisted (used when no PEMs are given).
 */
@ConfigurationProperties(prefix = "jwt")
public record JwtProperties(
        Long accessTokenExpiration,
        Long refreshTokenExpiration,
        String issuer,
        String audience,
        String privateKey,
        String publicKey,
        String keyId,
        String keyDir
) {
    public JwtProperties {
        if (accessTokenExpiration == null) accessTokenExpiration = 900_000L;
        if (refreshTokenExpiration == null) refreshTokenExpiration = 2_592_000_000L;
        if (issuer == null || issuer.isBlank()) issuer = "agentforge";
        if (audience == null || audience.isBlank()) audience = "agentforge-api";
        if (keyId == null || keyId.isBlank()) keyId = "agentforge-rs256-1";
    }
}
