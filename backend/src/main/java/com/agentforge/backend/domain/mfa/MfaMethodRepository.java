package com.agentforge.backend.domain.mfa;

import com.agentforge.backend.domain.user.User;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface MfaMethodRepository extends JpaRepository<MfaMethod, UUID> {

    List<MfaMethod> findByUser(User user);

    List<MfaMethod> findByUserAndStatus(User user, MfaStatus status);

    Optional<MfaMethod> findFirstByUserAndMethodTypeAndStatus(User user, MfaType type, MfaStatus status);

    Optional<MfaMethod> findByIdAndUser(UUID id, User user);

    boolean existsByUserAndStatus(User user, MfaStatus status);

    void deleteByUserAndStatus(User user, MfaStatus status);

    /** Records that a TOTP step was used; returns 0 when it (or a later step) already was. */
    @Modifying(flushAutomatically = true)
    @Query("update MfaMethod m set m.lastTotpStep = :step where m.id = :id and (m.lastTotpStep is null or m.lastTotpStep < :step)")
    int claimTotpStep(@Param("id") UUID id, @Param("step") long step);
}
