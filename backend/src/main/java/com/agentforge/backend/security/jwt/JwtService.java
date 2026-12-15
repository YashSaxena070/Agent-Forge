package com.agentforge.backend.security.jwt;

import com.agentforge.backend.domain.user.User;
import io.jsonwebtoken.Claims;
import io.jsonwebtoken.Jwts;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.Date;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import java.util.function.Function;

/** Issues and verifies RS256 JWTs. The "typ" claim separates access from refresh tokens. */
@Service
@RequiredArgsConstructor
public class JwtService {

    public static final String TYPE_ACCESS = "access";
    public static final String TYPE_REFRESH = "refresh";

    private final JwtProperties properties;
    private final JwtKeyProvider keys;

    public String generateAccessToken(User user) {
        Map<String, Object> claims = new HashMap<>();
        claims.put("typ", TYPE_ACCESS);
        claims.put("userId", user.getId().toString());
        claims.put("name", user.getFullName());
        claims.put("role", user.getSystemRole().name());
        claims.put("permissions", user.getSystemRole().getPermissions());
        return generateToken(claims, user.getEmail(), properties.accessTokenExpiration());
    }

    public String generateRefreshToken(User user) {
        Map<String, Object> claims = new HashMap<>();
        claims.put("typ", TYPE_REFRESH);
        return generateToken(claims, user.getEmail(), properties.refreshTokenExpiration());
    }

    private String generateToken(Map<String, Object> claims, String subject, long expirationMillis) {
        Date now = new Date();
        return Jwts.builder()
                .header().keyId(keys.keyId()).and()
                .claims(claims)
                .id(UUID.randomUUID().toString())
                .subject(subject)
                .issuedAt(now)
                .expiration(new Date(now.getTime() + expirationMillis))
                .issuer(properties.issuer())
                .audience().add(properties.audience()).and()
                .signWith(keys.privateKey(), Jwts.SIG.RS256)
                .compact();
    }

    public String extractUsername(String token) {
        return extractClaim(token, Claims::getSubject);
    }

    public String extractType(String token) {
        return extractClaim(token, c -> c.get("typ", String.class));
    }

    public <T> T extractClaim(String token, Function<Claims, T> resolver) {
        return resolver.apply(extractAllClaims(token));
    }

    /** Valid signature, issuer, audience and expiry, and the subject matches. */
    public boolean isTokenValid(String token, String email) {
        try {
            return extractUsername(token).equals(email);
        } catch (Exception e) {
            return false;
        }
    }

    public boolean isTokenValid(String token) {
        try {
            extractAllClaims(token);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    public boolean isAccessToken(String token) {
        try {
            return TYPE_ACCESS.equals(extractType(token));
        } catch (Exception e) {
            return false;
        }
    }

    private Claims extractAllClaims(String token) {
        return Jwts.parser()
                .verifyWith(keys.publicKey())
                .requireIssuer(properties.issuer())
                .requireAudience(properties.audience())
                .build()
                .parseSignedClaims(token)
                .getPayload();
    }
}
