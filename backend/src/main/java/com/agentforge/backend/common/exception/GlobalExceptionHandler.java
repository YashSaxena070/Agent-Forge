package com.agentforge.backend.common.exception;

import com.agentforge.backend.auth.exception.EmailAlreadyExistsException;
import com.agentforge.backend.auth.exception.InvalidCredentialsException;
import com.agentforge.backend.auth.exception.InvalidRefreshTokenException;
import com.agentforge.backend.auth.exception.InvalidTokenException;
import com.agentforge.backend.auth.exception.MfaRequiredException;
import com.agentforge.backend.auth.exception.RefreshTokenReuseException;
import com.agentforge.backend.auth.exception.TokenExpiredException;
import com.agentforge.backend.organization.exception.InvalidInvitationException;
import com.agentforge.backend.organization.exception.InvitationNotFoundException;
import com.agentforge.backend.organization.exception.MemberAlreadyExistsException;
import com.agentforge.backend.organization.exception.OrganizationAccessDeniedException;
import com.agentforge.backend.organization.exception.OrganizationNotFoundException;
import com.agentforge.backend.project.exception.ProjectAccessDeniedException;
import com.agentforge.backend.project.exception.ProjectNotFoundException;
import com.agentforge.backend.project.exception.ProjectSlugAlreadyExistsException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.ConstraintViolationException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.dao.OptimisticLockingFailureException;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.security.authentication.DisabledException;
import org.springframework.security.authentication.LockedException;
import org.springframework.security.core.AuthenticationException;
import org.springframework.validation.FieldError;
import org.springframework.web.HttpMediaTypeNotAcceptableException;
import org.springframework.web.HttpMediaTypeNotSupportedException;
import org.springframework.web.HttpRequestMethodNotSupportedException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.MissingRequestHeaderException;
import org.springframework.web.bind.MissingServletRequestParameterException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.HandlerMethodValidationException;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.springframework.web.multipart.MaxUploadSizeExceededException;
import org.springframework.web.servlet.NoHandlerFoundException;
import org.springframework.web.servlet.resource.NoResourceFoundException;

import java.time.LocalDateTime;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

/**
 * Turns every exception into the standard {@link ErrorResponse} envelope.
 *
 * <p>Expected failures (bad input, missing rights, conflicts) get a 4xx with a message written for
 * the user. Anything else is a 500 whose message carries only a short reference that matches the
 * logged stack trace, so internal details never reach the client.
 */
@RestControllerAdvice
public class GlobalExceptionHandler {

    private static final Logger LOG = LoggerFactory.getLogger(GlobalExceptionHandler.class);

    // ---- 400 -----------------------------------------------------------------------------------

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<ErrorResponse> handleValidation(MethodArgumentNotValidException exception, HttpServletRequest request) {
        Map<String, String> errors = new LinkedHashMap<>();
        for (FieldError error : exception.getBindingResult().getFieldErrors()) {
            errors.putIfAbsent(error.getField(), error.getDefaultMessage());
        }
        exception.getBindingResult().getGlobalErrors()
                .forEach(error -> errors.putIfAbsent(error.getObjectName(), error.getDefaultMessage()));
        return validation(errors, request);
    }

    @ExceptionHandler(ConstraintViolationException.class)
    public ResponseEntity<ErrorResponse> handleConstraintViolation(ConstraintViolationException exception, HttpServletRequest request) {
        Map<String, String> errors = new LinkedHashMap<>();
        exception.getConstraintViolations().forEach(v -> {
            String path = v.getPropertyPath().toString();
            errors.putIfAbsent(path.substring(path.lastIndexOf('.') + 1), v.getMessage());
        });
        return validation(errors, request);
    }

    @ExceptionHandler(HandlerMethodValidationException.class)
    public ResponseEntity<ErrorResponse> handleMethodValidation(HandlerMethodValidationException exception, HttpServletRequest request) {
        Map<String, String> errors = new LinkedHashMap<>();
        exception.getParameterValidationResults().forEach(result -> {
            String name = result.getMethodParameter().getParameterName();
            result.getResolvableErrors().forEach(e -> errors.putIfAbsent(name == null ? "request" : name, e.getDefaultMessage()));
        });
        return validation(errors, request);
    }

    @ExceptionHandler(HttpMessageNotReadableException.class)
    public ResponseEntity<ErrorResponse> handleUnreadable(HttpMessageNotReadableException exception, HttpServletRequest request) {
        String message = "The request body is missing or is not valid JSON.";
        Throwable cause = exception.getMostSpecificCause();
        if (cause instanceof com.fasterxml.jackson.databind.exc.InvalidFormatException invalid
                && !invalid.getPath().isEmpty()) {
            String field = invalid.getPath().get(invalid.getPath().size() - 1).getFieldName();
            if (invalid.getTargetType() != null && invalid.getTargetType().isEnum()) {
                message = "'" + field + "' must be one of " + java.util.Arrays.toString(invalid.getTargetType().getEnumConstants()) + ".";
            } else if (field != null) {
                message = "'" + field + "' has an invalid value.";
            }
        }
        return error(HttpStatus.BAD_REQUEST, "Bad Request", message, request);
    }

    @ExceptionHandler(MethodArgumentTypeMismatchException.class)
    public ResponseEntity<ErrorResponse> handleTypeMismatch(MethodArgumentTypeMismatchException exception, HttpServletRequest request) {
        Class<?> type = exception.getRequiredType();
        String expected = type == null ? "a valid value"
                : type == UUID.class ? "a UUID"
                : type.isEnum() ? "one of " + java.util.Arrays.toString(type.getEnumConstants())
                : Number.class.isAssignableFrom(type) || type.isPrimitive() ? "a number"
                : "a valid value";
        return error(HttpStatus.BAD_REQUEST, "Bad Request", "'" + exception.getName() + "' must be " + expected + ".", request);
    }

    @ExceptionHandler(MissingServletRequestParameterException.class)
    public ResponseEntity<ErrorResponse> handleMissingParam(MissingServletRequestParameterException exception, HttpServletRequest request) {
        return error(HttpStatus.BAD_REQUEST, "Bad Request", "The '" + exception.getParameterName() + "' parameter is required.", request);
    }

    @ExceptionHandler(MissingRequestHeaderException.class)
    public ResponseEntity<ErrorResponse> handleMissingHeader(MissingRequestHeaderException exception, HttpServletRequest request) {
        return error(HttpStatus.BAD_REQUEST, "Bad Request", "The '" + exception.getHeaderName() + "' header is required.", request);
    }

    @ExceptionHandler({IllegalArgumentException.class, InvalidInvitationException.class})
    public ResponseEntity<ErrorResponse> handleBadRequest(RuntimeException exception, HttpServletRequest request) {
        return error(HttpStatus.BAD_REQUEST, "Bad Request", exception.getMessage(), request);
    }

    // ---- 401 -----------------------------------------------------------------------------------

    @ExceptionHandler(MfaRequiredException.class)
    public ResponseEntity<ErrorResponse> handleMfaRequired(MfaRequiredException exception, HttpServletRequest request) {
        return error(HttpStatus.UNAUTHORIZED, exception.isInvalidCode() ? "MFA_INVALID" : "MFA_REQUIRED", exception.getMessage(), request);
    }

    @ExceptionHandler(AuthenticationException.class)
    public ResponseEntity<ErrorResponse> handleAuthentication(AuthenticationException exception, HttpServletRequest request) {
        String message = exception instanceof LockedException || exception instanceof DisabledException
                ? "This account is disabled or locked."
                : "Invalid email or password.";
        return error(HttpStatus.UNAUTHORIZED, "Unauthorized", message, request);
    }

    @ExceptionHandler(RefreshTokenReuseException.class)
    public ResponseEntity<ErrorResponse> handleRefreshTokenReuse(RefreshTokenReuseException exception, HttpServletRequest request) {
        return error(HttpStatus.UNAUTHORIZED, "Unauthorized", "Refresh token is no longer valid.", request);
    }

    @ExceptionHandler({InvalidRefreshTokenException.class, InvalidCredentialsException.class,
            InvalidTokenException.class, TokenExpiredException.class})
    public ResponseEntity<ErrorResponse> handleUnauthorized(RuntimeException exception, HttpServletRequest request) {
        return error(HttpStatus.UNAUTHORIZED, "Unauthorized", messageOr(exception, "Authentication is required."), request);
    }

    // ---- 403 -----------------------------------------------------------------------------------

    @ExceptionHandler({OrganizationAccessDeniedException.class, ProjectAccessDeniedException.class, AccessDeniedException.class})
    public ResponseEntity<ErrorResponse> handleForbidden(RuntimeException exception, HttpServletRequest request) {
        return error(HttpStatus.FORBIDDEN, "Forbidden", messageOr(exception, "You do not have permission to do this."), request);
    }

    @ExceptionHandler(org.springframework.security.access.AccessDeniedException.class)
    public ResponseEntity<ErrorResponse> handleSpringAccessDenied(
            org.springframework.security.access.AccessDeniedException exception, HttpServletRequest request) {
        return error(HttpStatus.FORBIDDEN, "Forbidden", "You do not have permission to do this.", request);
    }

    // ---- 404 / 405 / 406 / 413 / 415 -----------------------------------------------------------

    @ExceptionHandler({OrganizationNotFoundException.class, InvitationNotFoundException.class,
            ProjectNotFoundException.class, NotFoundException.class})
    public ResponseEntity<ErrorResponse> handleNotFound(RuntimeException exception, HttpServletRequest request) {
        return error(HttpStatus.NOT_FOUND, "Not Found", messageOr(exception, "Not found."), request);
    }

    @ExceptionHandler({NoResourceFoundException.class, NoHandlerFoundException.class})
    public ResponseEntity<ErrorResponse> handleNoRoute(Exception exception, HttpServletRequest request) {
        return error(HttpStatus.NOT_FOUND, "Not Found", "No such endpoint.", request);
    }

    @ExceptionHandler(HttpRequestMethodNotSupportedException.class)
    public ResponseEntity<ErrorResponse> handleMethodNotAllowed(HttpRequestMethodNotSupportedException exception, HttpServletRequest request) {
        ResponseEntity<ErrorResponse> response = error(HttpStatus.METHOD_NOT_ALLOWED, "Method Not Allowed",
                request.getMethod() + " is not supported here.", request);
        if (exception.getSupportedHttpMethods() == null || exception.getSupportedHttpMethods().isEmpty()) {
            return response;
        }
        HttpHeaders headers = new HttpHeaders();
        headers.setAllow(exception.getSupportedHttpMethods());
        return new ResponseEntity<>(response.getBody(), headers, HttpStatus.METHOD_NOT_ALLOWED);
    }

    @ExceptionHandler(HttpMediaTypeNotAcceptableException.class)
    public ResponseEntity<ErrorResponse> handleNotAcceptable(HttpMediaTypeNotAcceptableException exception, HttpServletRequest request) {
        return error(HttpStatus.NOT_ACCEPTABLE, "Not Acceptable", "This endpoint only produces JSON.", request);
    }

    @ExceptionHandler(MaxUploadSizeExceededException.class)
    public ResponseEntity<ErrorResponse> handleTooLarge(MaxUploadSizeExceededException exception, HttpServletRequest request) {
        return error(HttpStatus.PAYLOAD_TOO_LARGE, "Payload Too Large", "The request is too large.", request);
    }

    @ExceptionHandler(HttpMediaTypeNotSupportedException.class)
    public ResponseEntity<ErrorResponse> handleUnsupportedMedia(HttpMediaTypeNotSupportedException exception, HttpServletRequest request) {
        return error(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "Unsupported Media Type", "Send the request body as application/json.", request);
    }

    // ---- 409 / 429 -----------------------------------------------------------------------------

    @ExceptionHandler({ConflictException.class, EmailAlreadyExistsException.class,
            MemberAlreadyExistsException.class, ProjectSlugAlreadyExistsException.class})
    public ResponseEntity<ErrorResponse> handleConflict(RuntimeException exception, HttpServletRequest request) {
        return error(HttpStatus.CONFLICT, "Conflict", messageOr(exception, "This conflicts with existing data."), request);
    }

    @ExceptionHandler(DataIntegrityViolationException.class)
    public ResponseEntity<ErrorResponse> handleDataIntegrity(DataIntegrityViolationException exception, HttpServletRequest request) {
        LOG.warn("Data integrity violation on {} {}: {}", request.getMethod(), request.getRequestURI(),
                exception.getMostSpecificCause().getMessage());
        return error(HttpStatus.CONFLICT, "Conflict", "This conflicts with existing data. Refresh and try again.", request);
    }

    @ExceptionHandler(OptimisticLockingFailureException.class)
    public ResponseEntity<ErrorResponse> handleOptimisticLock(OptimisticLockingFailureException exception, HttpServletRequest request) {
        return error(HttpStatus.CONFLICT, "Conflict", "Someone else changed this at the same time. Refresh and try again.", request);
    }

    @ExceptionHandler(TooManyRequestsException.class)
    public ResponseEntity<ErrorResponse> handleTooMany(TooManyRequestsException exception, HttpServletRequest request) {
        ResponseEntity<ErrorResponse> body = error(HttpStatus.TOO_MANY_REQUESTS, "Too Many Requests", exception.getMessage(), request);
        return ResponseEntity.status(HttpStatus.TOO_MANY_REQUESTS)
                .header(HttpHeaders.RETRY_AFTER, String.valueOf(exception.getRetryAfterSeconds()))
                .body(body.getBody());
    }

    // ---- 500 -----------------------------------------------------------------------------------

    @ExceptionHandler(Exception.class)
    public ResponseEntity<ErrorResponse> handleGeneric(Exception exception, HttpServletRequest request) {
        String reference = UUID.randomUUID().toString().substring(0, 8);
        LOG.error("Unhandled exception [{}] on {} {}", reference, request.getMethod(), request.getRequestURI(), exception);
        return error(HttpStatus.INTERNAL_SERVER_ERROR, "Internal Server Error",
                "Something went wrong on our side. Reference: " + reference, request);
    }

    // ---- helpers -------------------------------------------------------------------------------

    private static ResponseEntity<ErrorResponse> validation(Map<String, String> errors, HttpServletRequest request) {
        String message = errors.size() == 1
                ? errors.entrySet().iterator().next().getKey() + ": " + errors.values().iterator().next()
                : "Some fields are invalid.";
        return ResponseEntity.badRequest().body(ErrorResponse.builder()
                .success(false)
                .status(HttpStatus.BAD_REQUEST.value())
                .error("Validation Failed")
                .message(message)
                .path(request.getRequestURI())
                .validationErrors(errors)
                .timestamp(LocalDateTime.now())
                .build());
    }

    private static String messageOr(Exception exception, String fallback) {
        String message = exception.getMessage();
        return message == null || message.isBlank() ? fallback : message;
    }

    private static ResponseEntity<ErrorResponse> error(HttpStatus status, String error, String message, HttpServletRequest request) {
        return ResponseEntity.status(status).body(ErrorResponse.builder()
                .success(false)
                .status(status.value())
                .error(error)
                .message(message)
                .path(request.getRequestURI())
                .timestamp(LocalDateTime.now())
                .build());
    }
}
