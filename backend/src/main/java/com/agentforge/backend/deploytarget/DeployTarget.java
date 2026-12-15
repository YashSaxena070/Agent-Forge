package com.agentforge.backend.deploytarget;

import com.agentforge.backend.common.entity.BaseEntity;
import com.agentforge.backend.domain.organization.Organization;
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

/**
 * A server the agent engine may deploy generated apps to. Connection secrets (TLS client
 * certificate + key, registry password) are encrypted with AES-256-GCM and never returned
 * by the public API; only the engine can read them through the internal API.
 */
@Entity
@Table(name = "deploy_targets")
@Getter
@Setter
@NoArgsConstructor
public class DeployTarget extends BaseEntity {

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "organization_id", nullable = false)
    private Organization organization;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "created_by", nullable = false)
    private User createdBy;

    @Column(nullable = false, length = 100)
    private String name;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 30)
    private DeployTargetType type;

    @Column(name = "docker_host", nullable = false, length = 255)
    private String dockerHost;

    @Column(name = "public_host", length = 255)
    private String publicHost;

    @Column(name = "registry_url", length = 255)
    private String registryUrl;

    @Column(name = "registry_username", length = 255)
    private String registryUsername;

    @Column(name = "secrets_encrypted", nullable = false, columnDefinition = "text")
    private String secretsEncrypted;

    @Column(name = "secrets_iv", nullable = false, length = 64)
    private String secretsIv;
}
