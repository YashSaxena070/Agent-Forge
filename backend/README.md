# AgentForge backend (Spring Boot)

Identity and control plane: registration/login with rotating refresh tokens and session
management, TOTP two-factor auth, organizations, projects and members, encrypted deploy
targets, and a hash-chained audit log. It issues **RS256** JWTs and publishes its public key at
`GET /api/v1/auth/.well-known/jwks.json`, which the agent engine uses to verify tokens.

```bash
./mvnw spring-boot:run          # needs PostgreSQL (docker compose up -d postgres)
./mvnw verify                   # unit tests; INTEGRATION_TESTS=true also runs the context test
```

Swagger UI (dev profile): http://localhost:8080/swagger-ui.html
