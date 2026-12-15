package com.agentforge.backend.domain.mfa;

import com.agentforge.backend.common.entity.BaseEntity;
import com.agentforge.backend.domain.user.User;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.Table;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.LocalDateTime;

/** A second factor registered by a user. Secrets are AES-GCM encrypted; backup codes are stored hashed. */
@Entity
@Table(name = "mfa_methods")
@Getter
@Setter
@NoArgsConstructor
public class MfaMethod extends BaseEntity {

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "user_id", nullable = false)
    private User user;

    @Enumerated(EnumType.STRING)
    @Column(name = "method_type", nullable = false, length = 20)
    private MfaType methodType;

    @Column(nullable = false, length = 100)
    private String name;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private MfaStatus status;

    @Column(name = "secret_encrypted", columnDefinition = "text")
    private String secretEncrypted;

    @Column(name = "secret_iv", length = 64)
    private String secretIv;

    /** JSON array of SHA-256 hashes of unused backup codes. */
    @Column(name = "backup_codes", columnDefinition = "text")
    private String backupCodes;

    @Column(name = "verified_at")
    private LocalDateTime verifiedAt;

    @Column(name = "last_used_at")
    private LocalDateTime lastUsedAt;

    @Column(name = "failed_attempts", nullable = false)
    private int failedAttempts = 0;

    @Column(name = "locked_until")
    private LocalDateTime lockedUntil;

    /** The last accepted TOTP time step (unix time / 30 s); codes from it or earlier steps are refused. */
    @Column(name = "last_totp_step")
    private Long lastTotpStep;

    public boolean isLocked() {
        return lockedUntil != null && lockedUntil.isAfter(LocalDateTime.now());
    }
}
