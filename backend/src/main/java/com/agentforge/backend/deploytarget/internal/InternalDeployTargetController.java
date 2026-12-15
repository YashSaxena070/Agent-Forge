package com.agentforge.backend.deploytarget.internal;

import com.agentforge.backend.common.response.ApiResponse;
import com.agentforge.backend.deploytarget.DeployTargetService;
import com.agentforge.backend.deploytarget.dto.ResolvedDeployTarget;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.UUID;

/**
 * Service-to-service API used by the agent engine at deploy time. Authenticated with a shared
 * secret (INTERNAL_API_TOKEN). Keep this path off the public ingress in production.
 */
@RestController
@RequestMapping("/api/v1/internal/deploy-targets")
@RequiredArgsConstructor
public class InternalDeployTargetController {

    private final DeployTargetService service;

    @Value("${app.internal-api-token:}")
    private String internalToken;

    @GetMapping("/{targetId}")
    public ResponseEntity<ApiResponse<ResolvedDeployTarget>> resolve(
            @PathVariable UUID targetId,
            @RequestParam UUID organizationId,
            @RequestParam UUID userId,
            @RequestHeader(value = "X-Internal-Token", required = false) String token) {
        if (!authorized(token)) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).build();
        }
        ResolvedDeployTarget target = service.resolve(targetId, organizationId, userId);
        return ResponseEntity.ok()
                .cacheControl(CacheControl.noStore())
                .body(ApiResponse.success(target));
    }

    private boolean authorized(String token) {
        if (internalToken == null || internalToken.length() < 32 || token == null) {
            return false;
        }
        return MessageDigest.isEqual(
                internalToken.getBytes(StandardCharsets.UTF_8), token.getBytes(StandardCharsets.UTF_8));
    }
}
