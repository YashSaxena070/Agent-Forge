package com.agentforge.backend.deploytarget;

import com.agentforge.backend.common.response.ApiResponse;
import com.agentforge.backend.deploytarget.dto.CreateDeployTargetRequest;
import com.agentforge.backend.deploytarget.dto.DeployTargetResponse;
import com.agentforge.backend.security.auth.CustomUserDetails;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/organizations/{organizationId}/deploy-targets")
@RequiredArgsConstructor
public class DeployTargetController {

    private final DeployTargetService service;

    @GetMapping
    public ResponseEntity<ApiResponse<List<DeployTargetResponse>>> list(
            @PathVariable UUID organizationId, @AuthenticationPrincipal CustomUserDetails principal) {
        List<DeployTargetResponse> targets = service.list(organizationId, principal.getUser());
        return ResponseEntity.ok(ApiResponse.success(targets));
    }

    @PostMapping
    public ResponseEntity<ApiResponse<DeployTargetResponse>> create(
            @PathVariable UUID organizationId,
            @Valid @RequestBody CreateDeployTargetRequest request,
            @AuthenticationPrincipal CustomUserDetails principal) {
        DeployTargetResponse created = service.create(organizationId, request, principal.getUser());
        return ResponseEntity.status(HttpStatus.CREATED).body(ApiResponse.success("Deploy target saved.", created));
    }

    @DeleteMapping("/{targetId}")
    public ResponseEntity<ApiResponse<Void>> delete(
            @PathVariable UUID organizationId,
            @PathVariable UUID targetId,
            @AuthenticationPrincipal CustomUserDetails principal) {
        service.delete(organizationId, targetId, principal.getUser());
        return ResponseEntity.ok(ApiResponse.<Void>success("Deploy target deleted.", null));
    }
}
