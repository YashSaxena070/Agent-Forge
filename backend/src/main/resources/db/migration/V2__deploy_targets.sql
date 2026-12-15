-- Servers the agent engine may deploy generated apps to. Secrets are AES-256-GCM encrypted.
CREATE TABLE deploy_targets (
    id                UUID PRIMARY KEY,
    created_at        TIMESTAMP    NOT NULL,
    updated_at        TIMESTAMP,
    organization_id   UUID         NOT NULL REFERENCES organizations (id) ON DELETE CASCADE,
    created_by        UUID         NOT NULL REFERENCES users (id),
    name              VARCHAR(100) NOT NULL,
    type              VARCHAR(30)  NOT NULL,
    docker_host       VARCHAR(255) NOT NULL,
    public_host       VARCHAR(255),
    registry_url      VARCHAR(255),
    registry_username VARCHAR(255),
    secrets_encrypted TEXT         NOT NULL,
    secrets_iv        VARCHAR(64)  NOT NULL,
    CONSTRAINT chk_deploy_target_type CHECK (type IN ('REMOTE_DOCKER_TLS'))
);
CREATE INDEX idx_deploy_targets_org ON deploy_targets (organization_id);
CREATE UNIQUE INDEX uk_deploy_targets_org_name ON deploy_targets (organization_id, lower(name));
