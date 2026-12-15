package com.agentforge.backend.auth.dto;

import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

public record LoginRequest(

        @NotBlank(message = "Email is required.")
        @Email(message = "Please provide a valid email.")
        String email,

        @NotBlank(message = "Password is required.")
        String password,

        /* Authenticator-app code or backup code; required when two-factor auth is enabled. */
        @Size(max = 12)
        String mfaCode

) {
}
