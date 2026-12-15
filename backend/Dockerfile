# syntax=docker/dockerfile:1
FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /src
COPY pom.xml .
RUN mvn -B -q dependency:go-offline
COPY src src
# tests are compiled and run in CI (mvn verify); the image build skips them entirely
RUN mvn -B -q package -Dmaven.test.skip=true

FROM eclipse-temurin:21-jre AS runtime
RUN groupadd --system app && useradd --system --gid app --uid 10001 app \
 # the JWT signing keys live here (a volume); Docker gives a new volume this directory's owner
 && mkdir -p /var/lib/agentforge/keys && chown app:app /var/lib/agentforge/keys && chmod 700 /var/lib/agentforge/keys
WORKDIR /app
COPY --from=build /src/target/backend-*.jar app.jar
USER app
EXPOSE 8080
ENV SPRING_PROFILES_ACTIVE=prod
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=75", "-XX:+ExitOnOutOfMemoryError", "-jar", "/app/app.jar"]
