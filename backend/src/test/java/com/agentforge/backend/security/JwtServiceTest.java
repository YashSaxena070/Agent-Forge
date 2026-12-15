package com.agentforge.backend.security;

import com.agentforge.backend.common.enums.SystemRole;
import com.agentforge.backend.domain.user.User;
import com.agentforge.backend.security.jwt.JwtKeyProvider;
import com.agentforge.backend.security.jwt.JwtProperties;
import com.agentforge.backend.security.jwt.JwtService;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;

class JwtServiceTest {

    private final JwtProperties props = new JwtProperties(60_000L, 120_000L, "agentforge", "agentforge-api", null, null, null, null);
    private final JwtKeyProvider keys = new JwtKeyProvider(props);
    private final JwtService jwt = new JwtService(props, keys);

    private User user() {
        User u = new User();
        u.setId(UUID.randomUUID());
        u.setEmail("tea@example.com");
        u.setFullName("Tea Lover");
        u.setSystemRole(SystemRole.USER);
        return u;
    }

    @Test
    void accessAndRefreshTokensAreDistinguished() {
        User u = user();
        String access = jwt.generateAccessToken(u);
        String refresh = jwt.generateRefreshToken(u);

        assertThat(jwt.isTokenValid(access, "tea@example.com")).isTrue();
        assertThat(jwt.isAccessToken(access)).isTrue();
        assertThat(jwt.isAccessToken(refresh)).isFalse();
        String userId = jwt.extractClaim(access, c -> c.get("userId", String.class));
        assertThat(userId).isEqualTo(u.getId().toString());
    }

    @Test
    void tokenFromAnotherKeyIsRejected() {
        JwtService other = new JwtService(props, new JwtKeyProvider(props));
        assertThat(jwt.isTokenValid(other.generateAccessToken(user()))).isFalse();
    }

    @Test
    @SuppressWarnings("unchecked")
    void jwksExposesPublicKey() {
        Map<String, Object> jwks = keys.jwks();
        List<Map<String, Object>> list = (List<Map<String, Object>>) jwks.get("keys");
        assertThat(list).hasSize(1);
        assertThat(list.get(0)).containsEntry("kty", "RSA").containsEntry("alg", "RS256").containsKey("n");
    }
}
