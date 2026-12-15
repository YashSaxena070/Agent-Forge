-- AgentForge identity & control-plane schema (consolidated baseline).
-- Replaces the old V1..V10 chain, in which V4 and V8 both created "projects".

CREATE TABLE users (
    id              UUID PRIMARY KEY,
    created_at      TIMESTAMP    NOT NULL,
    updated_at      TIMESTAMP,
    full_name       VARCHAR(100) NOT NULL,
    email           VARCHAR(150) NOT NULL,
    password        VARCHAR(255) NOT NULL,
    status          VARCHAR(30)  NOT NULL,
    system_role     VARCHAR(30)  NOT NULL,
    email_verified  BOOLEAN      NOT NULL DEFAULT FALSE,
    CONSTRAINT uk_users_email UNIQUE (email),
    CONSTRAINT chk_users_status CHECK (status IN ('ACTIVE', 'PENDING', 'BLOCKED', 'INACTIVE')),
    CONSTRAINT chk_users_role CHECK (system_role IN ('USER', 'SUPER_ADMIN'))
);

CREATE TABLE organizations (
    id          UUID PRIMARY KEY,
    created_at  TIMESTAMP    NOT NULL,
    updated_at  TIMESTAMP,
    name        VARCHAR(100) NOT NULL,
    slug        VARCHAR(100) NOT NULL,
    description VARCHAR(500),
    logo_url    VARCHAR(255),
    CONSTRAINT uk_organizations_slug UNIQUE (slug)
);

CREATE TABLE organization_members (
    id              UUID PRIMARY KEY,
    created_at      TIMESTAMP   NOT NULL,
    updated_at      TIMESTAMP,
    organization_id UUID        NOT NULL REFERENCES organizations (id) ON DELETE CASCADE,
    user_id         UUID        NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    role            VARCHAR(30) NOT NULL,
    CONSTRAINT uk_organization_user UNIQUE (organization_id, user_id),
    CONSTRAINT chk_member_role CHECK (role IN ('OWNER', 'ADMIN', 'DEVELOPER', 'VIEWER'))
);
CREATE INDEX idx_org_members_user ON organization_members (user_id);

CREATE TABLE organization_invitations (
    id              UUID PRIMARY KEY,
    created_at      TIMESTAMP    NOT NULL,
    updated_at      TIMESTAMP,
    organization_id UUID         NOT NULL REFERENCES organizations (id) ON DELETE CASCADE,
    invited_by      UUID         NOT NULL REFERENCES users (id),
    email           VARCHAR(320) NOT NULL,
    token           VARCHAR(512) NOT NULL,
    role            VARCHAR(30)  NOT NULL,
    status          VARCHAR(30)  NOT NULL,
    expires_at      TIMESTAMP    NOT NULL,
    accepted_at     TIMESTAMP,
    CONSTRAINT uk_organization_invitations_token UNIQUE (token),
    CONSTRAINT chk_invitation_role CHECK (role IN ('OWNER', 'ADMIN', 'DEVELOPER', 'VIEWER')),
    CONSTRAINT chk_invitation_status CHECK (status IN ('PENDING', 'ACCEPTED', 'REJECTED', 'EXPIRED', 'CANCELLED'))
);
CREATE INDEX idx_org_invitation_email ON organization_invitations (email);
CREATE INDEX idx_org_invitation_organization ON organization_invitations (organization_id);

CREATE TABLE projects (
    id              UUID PRIMARY KEY,
    created_at      TIMESTAMP     NOT NULL,
    updated_at      TIMESTAMP,
    organization_id UUID          NOT NULL REFERENCES organizations (id) ON DELETE CASCADE,
    name            VARCHAR(100)  NOT NULL,
    slug            VARCHAR(120)  NOT NULL,
    description     VARCHAR(1000),
    status          VARCHAR(30)   NOT NULL,
    CONSTRAINT uk_project_org_slug UNIQUE (organization_id, slug),
    CONSTRAINT chk_project_status CHECK (status IN ('DRAFT', 'ACTIVE', 'ARCHIVED', 'DELETED'))
);
CREATE INDEX idx_project_organization ON projects (organization_id);
CREATE INDEX idx_project_organization_status ON projects (organization_id, status);

CREATE TABLE project_members (
    id          UUID PRIMARY KEY,
    created_at  TIMESTAMP   NOT NULL,
    updated_at  TIMESTAMP,
    project_id  UUID        NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
    user_id     UUID        NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    role        VARCHAR(30) NOT NULL,
    CONSTRAINT uk_project_member_user UNIQUE (project_id, user_id),
    CONSTRAINT chk_project_member_role CHECK (role IN ('PROJECT_ADMIN', 'DEVELOPER', 'VIEWER'))
);
CREATE INDEX idx_project_member_project ON project_members (project_id);
CREATE INDEX idx_project_member_user ON project_members (user_id);

CREATE TABLE refresh_tokens (
    id           UUID PRIMARY KEY,
    created_at   TIMESTAMP    NOT NULL,
    updated_at   TIMESTAMP,
    token        VARCHAR(1024) NOT NULL,
    user_id      UUID         NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    expires_at   TIMESTAMP    NOT NULL,
    revoked      BOOLEAN      NOT NULL DEFAULT FALSE,
    device_name  VARCHAR(255),
    device_type  VARCHAR(50),
    user_agent   TEXT,
    ip_address   VARCHAR(100),
    last_used_at TIMESTAMP,
    CONSTRAINT uk_refresh_token UNIQUE (token)
);
CREATE INDEX idx_refresh_user ON refresh_tokens (user_id);

CREATE TABLE mfa_methods (
    id              UUID PRIMARY KEY,
    created_at      TIMESTAMP    NOT NULL,
    updated_at      TIMESTAMP,
    user_id         UUID         NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    method_type     VARCHAR(20)  NOT NULL,
    name            VARCHAR(100) NOT NULL,
    status          VARCHAR(20)  NOT NULL,
    secret_encrypted TEXT,
    secret_iv       VARCHAR(64),
    backup_codes    TEXT,
    verified_at     TIMESTAMP,
    last_used_at    TIMESTAMP,
    failed_attempts INT          NOT NULL DEFAULT 0,
    locked_until    TIMESTAMP
);
CREATE INDEX idx_mfa_user_status ON mfa_methods (user_id, status);

-- Append-only, hash-chained audit trail.
CREATE TABLE audit_logs (
    event_id      UUID PRIMARY KEY,
    event_type    VARCHAR(100) NOT NULL,
    severity      VARCHAR(20)  NOT NULL,
    occurred_at   TIMESTAMP WITH TIME ZONE NOT NULL,
    actor_id      UUID,
    actor_ip      VARCHAR(64),
    resource_type VARCHAR(100),
    resource_id   UUID,
    action        VARCHAR(100) NOT NULL,
    outcome       VARCHAR(20)  NOT NULL,
    details       TEXT,
    previous_hash VARCHAR(64),
    event_hash    VARCHAR(64)  NOT NULL,
    CONSTRAINT uk_audit_event_hash UNIQUE (event_hash)
);
CREATE INDEX idx_audit_occurred ON audit_logs (occurred_at);
CREATE INDEX idx_audit_actor_time ON audit_logs (actor_id, occurred_at);

-- Make the audit table append-only at the database level.
CREATE OR REPLACE FUNCTION audit_logs_immutable() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_audit_logs_immutable
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION audit_logs_immutable();
