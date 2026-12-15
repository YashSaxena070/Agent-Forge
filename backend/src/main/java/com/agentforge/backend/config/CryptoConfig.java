package com.agentforge.backend.config;

import com.agentforge.backend.common.util.CryptoUtil;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * AES-256-GCM encryption used for secrets at rest (TOTP secrets, deploy credentials).
 * ENCRYPTION_KEY must be 32 random bytes, base64 encoded:  openssl rand -base64 32
 */
@Configuration
public class CryptoConfig {

    @Bean
    public CryptoUtil cryptoUtil(@Value("${encryption.key}") String key) {
        CryptoUtil crypto = CryptoUtil.getInstance();
        crypto.initialize(key);
        return crypto;
    }
}
