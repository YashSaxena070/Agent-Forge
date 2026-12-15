package com.agentforge.backend.mfa;

import com.agentforge.backend.audit.AuditService;
import com.agentforge.backend.common.response.ApiResponse;
import com.agentforge.backend.domain.user.User;
import com.agentforge.backend.security.auth.CustomUserDetails;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.Map;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/mfa")
@RequiredArgsConstructor
public class MfaController {

    private final MfaService mfaService;
    private final AuditService auditService;

    public record SetupRequest(@Size(max = 100) String deviceName) {}

    public record ConfirmRequest(@NotNull UUID methodId, @NotBlank @Size(max = 12) String code) {}

    public record CodeRequest(@NotBlank @Size(max = 12) String code) {}

    @GetMapping("/status")
    public ResponseEntity<ApiResponse<Map<String, Object>>> status(@AuthenticationPrincipal CustomUserDetails principal) {
        User user = principal.getUser();
        Map<String, Object> data = Map.of(
                "enabled", mfaService.isEnabled(user),
                "methods", mfaService.methods(user));
        return ResponseEntity.ok(ApiResponse.success(data));
    }

    @PostMapping("/totp/setup")
    public ResponseEntity<ApiResponse<MfaService.TotpSetup>> setup(
            @AuthenticationPrincipal CustomUserDetails principal, @Valid @RequestBody(required = false) SetupRequest body) {
        MfaService.TotpSetup setup = mfaService.startTotpSetup(principal.getUser(), body == null ? null : body.deviceName());
        return ResponseEntity.ok(ApiResponse.success("Scan the QR code, then confirm with a code.", setup));
    }

    @PostMapping("/totp/confirm")
    public ResponseEntity<ApiResponse<Map<String, List<String>>>> confirm(
            @AuthenticationPrincipal CustomUserDetails principal, @Valid @RequestBody ConfirmRequest body) {
        List<String> codes = mfaService.confirmTotpSetup(principal.getUser(), body.methodId(), body.code());
        auditService.success("MFA", "MFA_ENABLED", principal.getId(), null, "USER", principal.getId());
        Map<String, List<String>> data = Map.of("backupCodes", codes);
        return ResponseEntity.ok(ApiResponse.success(
                "Two-factor authentication enabled. Store your backup codes safely.", data));
    }

    @PostMapping("/disable")
    public ResponseEntity<ApiResponse<Void>> disable(
            @AuthenticationPrincipal CustomUserDetails principal, @Valid @RequestBody CodeRequest body) {
        mfaService.disable(principal.getUser(), body.code());
        auditService.success("MFA", "MFA_DISABLED", principal.getId(), null, "USER", principal.getId());
        return ResponseEntity.ok(ApiResponse.<Void>success("Two-factor authentication disabled.", null));
    }
}
