package com.agentforge.backend.security.jwt;

import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.KeyFactory;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.interfaces.RSAPrivateKey;
import java.security.interfaces.RSAPublicKey;
import java.security.spec.PKCS8EncodedKeySpec;
import java.security.spec.X509EncodedKeySpec;
import java.util.Base64;
import java.util.List;
import java.util.Map;

/**
 * Holds the RSA signing key pair. Keys come from configuration (JWT_PRIVATE_KEY / JWT_PUBLIC_KEY,
 * PEM text or base64-encoded PEM). Without them an ephemeral key is generated, which is fine
 * for local development but logs out every user on restart.
 */
@Slf4j
@Component
public class JwtKeyProvider {

    private final RSAPrivateKey privateKey;
    private final RSAPublicKey publicKey;
    private final String keyId;

    public JwtKeyProvider(JwtProperties properties) {
        this.keyId = properties.keyId();
        try {
            if (notBlank(properties.privateKey())) {
                if (!notBlank(properties.publicKey())) {
                    throw new IllegalStateException("JWT_PUBLIC_KEY must be set together with JWT_PRIVATE_KEY");
                }
                KeyFactory kf = KeyFactory.getInstance("RSA");
                this.privateKey = (RSAPrivateKey) kf.generatePrivate(
                        new PKCS8EncodedKeySpec(pemBody(properties.privateKey(), "PRIVATE KEY")));
                this.publicKey = (RSAPublicKey) kf.generatePublic(
                        new X509EncodedKeySpec(pemBody(properties.publicKey(), "PUBLIC KEY")));
            } else if (notBlank(properties.keyDir())) {
                KeyPair pair;
                try {
                    pair = loadOrCreate(Path.of(properties.keyDir()));
                } catch (java.io.IOException e) {
                    // Don't take the whole service down over a volume permission problem.
                    log.error("Cannot read or write JWT keys in {} ({}). Falling back to a temporary key: "
                            + "everyone is signed out on restart. Fix: make the directory writable by the "
                            + "service user, e.g. remove and recreate the Docker volume (docker compose down -v).",
                            properties.keyDir(), e.toString());
                    pair = generate();
                }
                this.privateKey = (RSAPrivateKey) pair.getPrivate();
                this.publicKey = (RSAPublicKey) pair.getPublic();
            } else {
                log.warn("No JWT key configured: generating an ephemeral RSA key. "
                        + "Tokens will not survive a restart. Set JWT_KEY_DIR or JWT_PRIVATE_KEY/JWT_PUBLIC_KEY.");
                KeyPair pair = generate();
                this.privateKey = (RSAPrivateKey) pair.getPrivate();
                this.publicKey = (RSAPublicKey) pair.getPublic();
            }
        } catch (IllegalStateException e) {
            throw e;
        } catch (Exception e) {
            throw new IllegalStateException("Invalid JWT key configuration: " + e.getMessage(), e);
        }
    }

    private static KeyPair generate() throws Exception {
        KeyPairGenerator gen = KeyPairGenerator.getInstance("RSA");
        gen.initialize(2048);
        return gen.generateKeyPair();
    }

    /** Loads the key pair from dir, or generates it once and stores it there (owner-only permissions). */
    private static KeyPair loadOrCreate(Path dir) throws Exception {
        Path priv = dir.resolve("jwt-private.pem");
        Path pub = dir.resolve("jwt-public.pem");
        KeyFactory kf = KeyFactory.getInstance("RSA");
        if (Files.exists(priv) && Files.exists(pub)) {
            return new KeyPair(
                    kf.generatePublic(new X509EncodedKeySpec(pemBody(Files.readString(pub), "PUBLIC KEY"))),
                    kf.generatePrivate(new PKCS8EncodedKeySpec(pemBody(Files.readString(priv), "PRIVATE KEY"))));
        }
        Files.createDirectories(dir);
        KeyPair pair = generate();
        Files.writeString(priv, pem("PRIVATE KEY", pair.getPrivate().getEncoded()));
        Files.writeString(pub, pem("PUBLIC KEY", pair.getPublic().getEncoded()));
        try {
            Files.setPosixFilePermissions(priv, PosixFilePermissions.fromString("rw-------"));
        } catch (UnsupportedOperationException ignored) {
            // non-POSIX file system (Windows): rely on directory permissions
        }
        log.info("Generated a new JWT signing key in {}", dir);
        return pair;
    }

    private static String pem(String type, byte[] der) {
        String body = Base64.getMimeEncoder(64, "\n".getBytes(StandardCharsets.US_ASCII)).encodeToString(der);
        return "-----BEGIN " + type + "-----\n" + body + "\n-----END " + type + "-----\n";
    }

    public RSAPrivateKey privateKey() {
        return privateKey;
    }

    public RSAPublicKey publicKey() {
        return publicKey;
    }

    public String keyId() {
        return keyId;
    }

    /** RFC 7517 JSON Web Key Set containing the public key. */
    public Map<String, Object> jwks() {
        Base64.Encoder b64 = Base64.getUrlEncoder().withoutPadding();
        Map<String, Object> jwk = Map.of(
                "kty", "RSA",
                "use", "sig",
                "alg", "RS256",
                "kid", keyId,
                "n", b64.encodeToString(unsigned(publicKey.getModulus())),
                "e", b64.encodeToString(unsigned(publicKey.getPublicExponent()))
        );
        return Map.of("keys", List.of(jwk));
    }

    private static byte[] unsigned(BigInteger value) {
        byte[] bytes = value.toByteArray();
        if (bytes.length > 1 && bytes[0] == 0) {
            byte[] trimmed = new byte[bytes.length - 1];
            System.arraycopy(bytes, 1, trimmed, 0, trimmed.length);
            return trimmed;
        }
        return bytes;
    }

    private static boolean notBlank(String s) {
        return s != null && !s.isBlank();
    }

    static byte[] pemBody(String value, String type) {
        String pem = value.trim();
        if (!pem.contains("-----BEGIN")) {
            // allow base64-encoded PEM (handy for single-line environment variables)
            pem = new String(Base64.getDecoder().decode(pem.replaceAll("\\s", "")), StandardCharsets.UTF_8);
        }
        String body = pem
                .replace("-----BEGIN " + type + "-----", "")
                .replace("-----END " + type + "-----", "")
                .replace("\\n", "")
                .replaceAll("\\s", "");
        return Base64.getDecoder().decode(body);
    }
}
