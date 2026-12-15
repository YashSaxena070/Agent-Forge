"""Authentication: the Spring Boot backend issues RS256 JWTs; the engine verifies them via JWKS."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings

_bearer = HTTPBearer(auto_error=False)
_jwks_clients: dict[str, jwt.PyJWKClient] = {}


@dataclass(frozen=True)
class Principal:
    user_id: str
    email: str
    role: str
    token: str

    @property
    def is_admin(self) -> bool:
        return self.role == "SUPER_ADMIN"


def _jwks(url: str) -> jwt.PyJWKClient:
    client = _jwks_clients.get(url)
    if client is None:
        client = jwt.PyJWKClient(url, cache_jwk_set=True, lifespan=300, timeout=10)
        _jwks_clients[url] = client
    return client


def decode_token(token: str, settings: Settings) -> dict:
    key = _jwks(settings.jwks_url).get_signing_key_from_jwt(token)  # type: ignore[arg-type]
    return jwt.decode(
        token,
        key.key,
        algorithms=["RS256"],
        audience=settings.jwt_audience,
        issuer=settings.jwt_issuer,
        options={"require": ["exp", "sub", "iss"]},
    )


async def get_principal(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> Principal:
    services = getattr(request.app.state, "services", None)
    settings: Settings = services.settings if services else get_settings()
    if settings.auth_disabled:
        return Principal(user_id="00000000-0000-0000-0000-000000000001", email="dev@localhost", role="SUPER_ADMIN", token="")

    token = creds.credentials if creds else request.query_params.get("access_token")
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token", {"WWW-Authenticate": "Bearer"})
    try:
        claims = await asyncio.to_thread(decode_token, token, settings)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token expired", {"WWW-Authenticate": "Bearer"}) from None
    except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Invalid token: {exc}", {"WWW-Authenticate": "Bearer"}) from None

    if claims.get("typ") not in (None, "access"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not an access token")
    user_id = claims.get("userId")
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token has no userId claim")
    return Principal(user_id=str(user_id), email=claims["sub"], role=str(claims.get("role", "USER")), token=token)
