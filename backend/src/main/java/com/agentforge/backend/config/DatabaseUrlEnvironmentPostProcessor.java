package com.agentforge.backend.config;

import java.net.URI;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;
import java.util.StringJoiner;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.env.EnvironmentPostProcessor;
import org.springframework.core.Ordered;
import org.springframework.core.env.ConfigurableEnvironment;
import org.springframework.core.env.MapPropertySource;

/**
 * Accepts the plain Postgres URL hosted providers hand out (Neon, Supabase, RDS, Render...) as DATABASE_URL:
 * {@code postgresql://user:pass@host/db?sslmode=require}. It is turned into the JDBC URL, user and password
 * Spring needs. A {@code jdbc:} URL is left alone.
 *
 * <p>Neon's pooled host ({@code ...-pooler...}) runs PgBouncer in transaction mode, which breaks the
 * session-level lock Flyway takes while migrating, so migrations use the direct host.
 */
public class DatabaseUrlEnvironmentPostProcessor implements EnvironmentPostProcessor, Ordered {

    static final String SOURCE = "agentforgeDatabaseUrl";

    @Override
    public void postProcessEnvironment(ConfigurableEnvironment env, SpringApplication application) {
        String url = env.getProperty("DATABASE_URL");
        if (url == null || !(url.startsWith("postgres://") || url.startsWith("postgresql://"))) {
            return;
        }
        env.getPropertySources().addFirst(new MapPropertySource(SOURCE, convert(url)));
    }

    static Map<String, Object> convert(String url) {
        URI uri = URI.create(url.replaceFirst("^postgres(ql)?://", "postgresql://"));
        String host = uri.getHost();
        String port = uri.getPort() > 0 ? ":" + uri.getPort() : "";
        String database = uri.getPath() == null || uri.getPath().length() <= 1 ? "/postgres" : uri.getPath();

        StringJoiner params = new StringJoiner("&");
        if (uri.getRawQuery() != null) {
            for (String pair : uri.getRawQuery().split("&")) {
                String key = pair.split("=", 2)[0];
                // the JDBC driver knows sslmode; libpq's channel_binding has a different name and is optional
                if (!key.isEmpty() && !key.equals("channel_binding")) {
                    params.add(pair);
                }
            }
        }
        String query = params.length() > 0 ? "?" + params : "";

        Map<String, Object> props = new HashMap<>();
        props.put("spring.datasource.url", "jdbc:postgresql://" + host + port + database + query);
        String userInfo = uri.getRawUserInfo();
        if (userInfo != null) {
            String[] parts = userInfo.split(":", 2);
            props.put("spring.datasource.username", decode(parts[0]));
            if (parts.length > 1) {
                props.put("spring.datasource.password", decode(parts[1]));
            }
        }
        if (host != null && host.contains("-pooler.")) {
            String direct = host.replace("-pooler.", ".");
            props.put("spring.flyway.url", "jdbc:postgresql://" + direct + port + database + query);
            props.put("spring.flyway.user", props.getOrDefault("spring.datasource.username", ""));
            props.put("spring.flyway.password", props.getOrDefault("spring.datasource.password", ""));
        }
        return props;
    }

    private static String decode(String value) {
        return URLDecoder.decode(value, StandardCharsets.UTF_8);
    }

    @Override
    public int getOrder() {
        return Ordered.LOWEST_PRECEDENCE;
    }
}
