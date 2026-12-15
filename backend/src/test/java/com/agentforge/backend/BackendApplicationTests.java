package com.agentforge.backend;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.boot.test.context.SpringBootTest;

/** Full context test; needs a PostgreSQL database (CI provides one via a service container). */
@SpringBootTest
@EnabledIfEnvironmentVariable(named = "INTEGRATION_TESTS", matches = "true")
class BackendApplicationTests {

    @Test
    void contextLoads() {
    }
}
