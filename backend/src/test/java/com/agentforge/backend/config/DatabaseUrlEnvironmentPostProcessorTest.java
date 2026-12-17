package com.agentforge.backend.config;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.mock.env.MockEnvironment;

class DatabaseUrlEnvironmentPostProcessorTest {

    @Test
    void hostedUrlBecomesJdbcWithCredentialsAndDirectHostForMigrations() {
        Map<String, Object> p = DatabaseUrlEnvironmentPostProcessor.convert(
                "postgresql://neondb_owner:p%40ss@ep-x-pooler.c-9.us-east-2.aws.neon.tech/neondb"
                        + "?sslmode=require&channel_binding=require");
        assertThat(p.get("spring.datasource.url"))
                .isEqualTo("jdbc:postgresql://ep-x-pooler.c-9.us-east-2.aws.neon.tech/neondb?sslmode=require");
        assertThat(p.get("spring.datasource.username")).isEqualTo("neondb_owner");
        assertThat(p.get("spring.datasource.password")).isEqualTo("p@ss");
        assertThat(p.get("spring.flyway.url"))
                .isEqualTo("jdbc:postgresql://ep-x.c-9.us-east-2.aws.neon.tech/neondb?sslmode=require");
        assertThat(p.get("spring.flyway.password")).isEqualTo("p@ss");
    }

    @Test
    void directHostAndPortNeedNoSeparateMigrationUrl() {
        Map<String, Object> p = DatabaseUrlEnvironmentPostProcessor.convert("postgres://u:pw@db.example.com:6543/app");
        assertThat(p.get("spring.datasource.url")).isEqualTo("jdbc:postgresql://db.example.com:6543/app");
        assertThat(p).doesNotContainKey("spring.flyway.url");
    }

    @Test
    void jdbcUrlIsLeftAlone() {
        MockEnvironment env = new MockEnvironment().withProperty("DATABASE_URL", "jdbc:postgresql://postgres:5432/agentforge");
        new DatabaseUrlEnvironmentPostProcessor().postProcessEnvironment(env, null);
        assertThat(env.getPropertySources().contains(DatabaseUrlEnvironmentPostProcessor.SOURCE)).isFalse();
    }
}
