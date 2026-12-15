-- Remember the last accepted TOTP time step so a code can only be used once.
ALTER TABLE mfa_methods ADD COLUMN last_totp_step BIGINT;
