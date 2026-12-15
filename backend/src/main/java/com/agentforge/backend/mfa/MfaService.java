package com.agentforge.backend.mfa;

import com.agentforge.backend.common.exception.ConflictException;
import com.agentforge.backend.common.exception.NotFoundException;
import com.agentforge.backend.common.util.CryptoUtil;
import com.agentforge.backend.domain.mfa.MfaMethod;
import com.agentforge.backend.domain.mfa.MfaMethodRepository;
import com.agentforge.backend.domain.mfa.MfaStatus;
import com.agentforge.backend.domain.mfa.MfaType;
import com.agentforge.backend.domain.user.User;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.warrenstrange.googleauth.GoogleAuthenticator;
import com.warrenstrange.googleauth.GoogleAuthenticatorKey;
import com.warrenstrange.googleauth.GoogleAuthenticatorQRGenerator;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;

/** TOTP (authenticator app) second factor with one-time backup codes. */
@Service
@RequiredArgsConstructor
public class MfaService {

    private static final SecureRandom RANDOM = new SecureRandom();
    private static final String CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    private static final long TOTP_STEP_MILLIS = 30_000L;
    /** Steps accepted either side of now, for clock drift between phone and server. */
    private static final int TOTP_DRIFT_STEPS = 1;

    private final MfaMethodRepository repository;
    private final CryptoUtil crypto;
    private final ObjectMapper objectMapper;
    private final GoogleAuthenticator authenticator = new GoogleAuthenticator();

    @Value("${mfa.totp.issuer:AgentForge}")
    private String issuer;

    @Value("${mfa.max-failed-attempts:5}")
    private int maxFailedAttempts;

    @Value("${mfa.lockout-minutes:15}")
    private int lockoutMinutes;

    public record TotpSetup(UUID methodId, String secret, String otpauthUrl) {}

    public record MethodView(UUID id, MfaType type, String name, MfaStatus status, LocalDateTime verifiedAt,
                             LocalDateTime lastUsedAt) {}

    @Transactional(readOnly = true)
    public boolean isEnabled(User user) {
        return repository.findFirstByUserAndMethodTypeAndStatus(user, MfaType.TOTP, MfaStatus.ACTIVE).isPresent();
    }

    @Transactional
    public TotpSetup startTotpSetup(User user, String deviceName) {
        if (isEnabled(user)) {
            throw new ConflictException("Two-factor authentication is already enabled.");
        }
        repository.deleteByUserAndStatus(user, MfaStatus.PENDING_SETUP);
        GoogleAuthenticatorKey key = authenticator.createCredentials();
        CryptoUtil.EncryptionResult enc = crypto.encrypt(key.getKey());

        MfaMethod method = new MfaMethod();
        method.setUser(user);
        method.setMethodType(MfaType.TOTP);
        method.setName(deviceName == null || deviceName.isBlank() ? "Authenticator app" : deviceName.trim());
        method.setStatus(MfaStatus.PENDING_SETUP);
        method.setSecretEncrypted(enc.encrypted());
        method.setSecretIv(enc.iv());
        repository.save(method);

        String url = GoogleAuthenticatorQRGenerator.getOtpAuthTotpURL(issuer, user.getEmail(), key);
        return new TotpSetup(method.getId(), key.getKey(), url);
    }

    /** Activates TOTP and returns freshly generated backup codes (shown to the user once). */
    @Transactional
    public List<String> confirmTotpSetup(User user, UUID methodId, String code) {
        MfaMethod method = repository.findByIdAndUser(methodId, user)
                .orElseThrow(() -> new NotFoundException("MFA setup not found"));
        if (method.getStatus() != MfaStatus.PENDING_SETUP) {
            throw new ConflictException("This authenticator is already set up. Start the setup again to replace it.");
        }
        if (!checkTotp(method, code)) {
            throw new IllegalArgumentException("Invalid verification code");
        }
        List<String> codes = generateBackupCodes();
        method.setBackupCodes(writeHashes(codes.stream().map(MfaService::sha256).toList()));
        method.setStatus(MfaStatus.ACTIVE);
        method.setVerifiedAt(LocalDateTime.now());
        repository.save(method);
        return codes;
    }

    /** Verifies a login code: 6-digit TOTP or a one-time backup code. */
    @Transactional
    public boolean verify(User user, String code) {
        MfaMethod method = repository.findFirstByUserAndMethodTypeAndStatus(user, MfaType.TOTP, MfaStatus.ACTIVE)
                .orElse(null);
        if (method == null || code == null || code.isBlank()) {
            return false;
        }
        if (method.isLocked()) {
            return false;
        }
        String normalized = code.replaceAll("[\\s-]", "").toUpperCase();
        boolean ok = checkTotp(method, normalized) || consumeBackupCode(method, normalized);
        if (ok) {
            method.setFailedAttempts(0);
            method.setLockedUntil(null);
            method.setLastUsedAt(LocalDateTime.now());
        } else {
            method.setFailedAttempts(method.getFailedAttempts() + 1);
            if (method.getFailedAttempts() >= maxFailedAttempts) {
                method.setLockedUntil(LocalDateTime.now().plusMinutes(lockoutMinutes));
                method.setFailedAttempts(0);
            }
        }
        repository.save(method);
        return ok;
    }

    @Transactional
    public void disable(User user, String code) {
        if (!verify(user, code)) {
            throw new IllegalArgumentException("Invalid verification code");
        }
        repository.findByUserAndStatus(user, MfaStatus.ACTIVE).forEach(m -> {
            m.setStatus(MfaStatus.INACTIVE);
            m.setSecretEncrypted(null);
            m.setSecretIv(null);
            m.setBackupCodes(null);
            repository.save(m);
        });
    }

    @Transactional(readOnly = true)
    public List<MethodView> methods(User user) {
        return repository.findByUser(user).stream()
                .filter(m -> m.getStatus() != MfaStatus.INACTIVE)
                .map(m -> new MethodView(m.getId(), m.getMethodType(), m.getName(), m.getStatus(),
                        m.getVerifiedAt(), m.getLastUsedAt()))
                .toList();
    }

    // ── helpers ─────────────────────────────────────────────────────────

    /**
     * Accepts a 6-digit code from the current 30 s step or one step either side. Each step is accepted
     * at most once, so a code that was seen (shoulder-surfed, phished, logged) cannot be replayed.
     */
    private boolean checkTotp(MfaMethod method, String code) {
        if (code == null || !code.matches("\\d{6}")) {
            return false;
        }
        String secret = crypto.decrypt(method.getSecretEncrypted(), method.getSecretIv()).orElse(null);
        if (secret == null) {
            return false;
        }
        int submitted = Integer.parseInt(code);
        long current = System.currentTimeMillis() / TOTP_STEP_MILLIS;
        for (long step = current - TOTP_DRIFT_STEPS; step <= current + TOTP_DRIFT_STEPS; step++) {
            if (authenticator.getTotpPassword(secret, step * TOTP_STEP_MILLIS) != submitted) {
                continue;
            }
            Long last = method.getLastTotpStep();
            // the conditional update makes two concurrent sign-ins with the same code race safely
            if ((last != null && step <= last) || repository.claimTotpStep(method.getId(), step) != 1) {
                return false;
            }
            method.setLastTotpStep(step);
            return true;
        }
        return false;
    }

    private boolean consumeBackupCode(MfaMethod method, String code) {
        if (method.getBackupCodes() == null || code.length() != 10) {
            return false;
        }
        List<String> hashes = new ArrayList<>(readHashes(method.getBackupCodes()));
        boolean removed = hashes.remove(sha256(code));
        if (removed) {
            method.setBackupCodes(writeHashes(hashes));
        }
        return removed;
    }

    private static List<String> generateBackupCodes() {
        List<String> codes = new ArrayList<>();
        for (int i = 0; i < 10; i++) {
            StringBuilder sb = new StringBuilder();
            for (int j = 0; j < 10; j++) {
                sb.append(CODE_ALPHABET.charAt(RANDOM.nextInt(CODE_ALPHABET.length())));
            }
            codes.add(sb.toString());
        }
        return codes;
    }

    private List<String> readHashes(String json) {
        try {
            return objectMapper.readValue(json, new TypeReference<List<String>>() {});
        } catch (Exception e) {
            return List.of();
        }
    }

    private String writeHashes(List<String> hashes) {
        try {
            return objectMapper.writeValueAsString(hashes);
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    private static String sha256(String value) {
        try {
            return HexFormat.of().formatHex(
                    MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }
}
