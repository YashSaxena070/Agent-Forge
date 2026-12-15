package com.agentforge.backend.security;

import com.agentforge.backend.common.util.CryptoUtil;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class CryptoUtilTest {

    @Test
    void cryptoRoundTrip() {
        CryptoUtil crypto = CryptoUtil.getInstance();
        crypto.initialize("ZGV2LW9ubHktZW5jcnlwdGlvbi1rZXktMzItYnl0ZXM=");
        CryptoUtil.EncryptionResult enc = crypto.encrypt("-----BEGIN PRIVATE KEY-----secret");
        assertThat(enc.encrypted()).doesNotContain("secret");
        assertThat(crypto.decrypt(enc.encrypted(), enc.iv())).contains("-----BEGIN PRIVATE KEY-----secret");
    }
}
