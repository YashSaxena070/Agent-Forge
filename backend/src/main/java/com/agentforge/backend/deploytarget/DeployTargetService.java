package com.agentforge.backend.deploytarget;

import com.agentforge.backend.audit.AuditService;
import com.agentforge.backend.common.enums.OrganizationRole;
import com.agentforge.backend.common.exception.NotFoundException;
import com.agentforge.backend.common.util.CryptoUtil;
import com.agentforge.backend.deploytarget.dto.CreateDeployTargetRequest;
import com.agentforge.backend.deploytarget.dto.DeployTargetResponse;
import com.agentforge.backend.deploytarget.dto.DeployTargetSecrets;
import com.agentforge.backend.deploytarget.dto.ResolvedDeployTarget;
import com.agentforge.backend.domain.organization.Organization;
import com.agentforge.backend.domain.user.User;
import com.agentforge.backend.domain.user.UserRepository;
import com.agentforge.backend.organization.service.OrganizationAccessService;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.Map;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class DeployTargetService {

    private static final OrganizationRole[] CAN_DEPLOY = {
            OrganizationRole.OWNER, OrganizationRole.ADMIN, OrganizationRole.DEVELOPER
    };

    private final DeployTargetRepository repository;
    private final OrganizationAccessService organizationAccess;
    private final UserRepository userRepository;
    private final CryptoUtil crypto;
    private final ObjectMapper objectMapper;
    private final AuditService auditService;

    @Transactional
    public DeployTargetResponse create(UUID organizationId, CreateDeployTargetRequest request, User user) {
        organizationAccess.requireRole(organizationId, user, CAN_DEPLOY);
        Organization organization = organizationAccess.getOrganization(organizationId, user);
        if (repository.existsByOrganization_IdAndNameIgnoreCase(organizationId, request.name().trim())) {
            throw new com.agentforge.backend.common.exception.ConflictException("A deploy target with this name already exists.");
        }
        requirePem(request.tlsCaCert(), "CA certificate", "CERTIFICATE");
        requirePem(request.tlsClientCert(), "client certificate", "CERTIFICATE");
        requirePem(request.tlsClientKey(), "client key", "PRIVATE KEY");

        DeployTargetSecrets secrets = new DeployTargetSecrets(
                request.tlsCaCert().trim(), request.tlsClientCert().trim(), request.tlsClientKey().trim(),
                blankToNull(request.registryPassword()));
        CryptoUtil.EncryptionResult enc = crypto.encrypt(toJson(secrets));

        DeployTarget target = new DeployTarget();
        target.setOrganization(organization);
        target.setCreatedBy(user);
        target.setName(request.name().trim());
        target.setType(DeployTargetType.REMOTE_DOCKER_TLS);
        target.setDockerHost(request.dockerHost().trim());
        target.setPublicHost(blankToNull(request.publicHost()));
        target.setRegistryUrl(blankToNull(request.registryUrl()));
        target.setRegistryUsername(blankToNull(request.registryUsername()));
        target.setSecretsEncrypted(enc.encrypted());
        target.setSecretsIv(enc.iv());
        repository.save(target);

        auditService.success("DEPLOY_TARGET", "CREATED", user.getId(), null, "DEPLOY_TARGET", target.getId());
        return toResponse(target, user.getEmail());
    }

    @Transactional(readOnly = true)
    public List<DeployTargetResponse> list(UUID organizationId, User user) {
        organizationAccess.requireMember(organizationId, user);
        return repository.findByOrganization_IdOrderByCreatedAtDesc(organizationId).stream()
                .map(t -> toResponse(t, t.getCreatedBy().getEmail()))
                .toList();
    }

    @Transactional
    public void delete(UUID organizationId, UUID targetId, User user) {
        DeployTarget target = repository.findByIdAndOrganization_Id(targetId, organizationId)
                .orElseThrow(() -> new NotFoundException("Deploy target not found"));
        boolean owner = target.getCreatedBy().getId().equals(user.getId());
        if (!owner) {
            organizationAccess.requireRole(organizationId, user, OrganizationRole.OWNER, OrganizationRole.ADMIN);
        } else {
            organizationAccess.requireMember(organizationId, user);
        }
        repository.delete(target);
        auditService.success("DEPLOY_TARGET", "DELETED", user.getId(), null, "DEPLOY_TARGET", targetId);
    }

    /** Internal: decrypt credentials for the engine, re-checking that the user may deploy. */
    @Transactional(readOnly = true)
    public ResolvedDeployTarget resolve(UUID targetId, UUID organizationId, UUID userId) {
        User user = userRepository.findById(userId).orElseThrow(() -> new NotFoundException("User not found"));
        organizationAccess.requireRole(organizationId, user, CAN_DEPLOY);
        DeployTarget target = repository.findByIdAndOrganization_Id(targetId, organizationId)
                .orElseThrow(() -> new NotFoundException("Deploy target not found"));
        String json = crypto.decrypt(target.getSecretsEncrypted(), target.getSecretsIv())
                .orElseThrow(() -> new IllegalStateException("Deploy target secrets cannot be decrypted (wrong ENCRYPTION_KEY?)"));
        DeployTargetSecrets secrets = fromJson(json);
        auditService.record("DEPLOY_TARGET", "SECRETS_RESOLVED", "SUCCESS", userId, null,
                "DEPLOY_TARGET", targetId, Map.of("by", "agent-engine"));
        return new ResolvedDeployTarget(
                target.getId(), target.getName(), target.getType(), target.getDockerHost(), target.getPublicHost(),
                secrets.tlsCaCert(), secrets.tlsClientCert(), secrets.tlsClientKey(),
                target.getRegistryUrl(), target.getRegistryUsername(), secrets.registryPassword());
    }

    private DeployTargetResponse toResponse(DeployTarget t, String createdBy) {
        return new DeployTargetResponse(
                t.getId(), t.getOrganization().getId(), t.getName(), t.getType(), t.getDockerHost(),
                t.getPublicHost(), t.getRegistryUrl(), t.getRegistryUsername(),
                t.getRegistryUsername() != null, createdBy, t.getCreatedAt());
    }

    private static void requirePem(String value, String label, String type) {
        if (value == null || !value.contains("-----BEGIN") || !value.contains(type)) {
            throw new IllegalArgumentException("The " + label + " must be PEM encoded (-----BEGIN " + type + "-----)");
        }
    }

    private static String blankToNull(String s) {
        return s == null || s.isBlank() ? null : s.trim();
    }

    private String toJson(DeployTargetSecrets secrets) {
        try {
            return objectMapper.writeValueAsString(secrets);
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    private DeployTargetSecrets fromJson(String json) {
        try {
            return objectMapper.readValue(json, DeployTargetSecrets.class);
        } catch (Exception e) {
            throw new IllegalStateException("Corrupted deploy target secrets", e);
        }
    }
}
