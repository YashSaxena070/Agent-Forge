"""The signed-in user's own model provider and API key (bring your own key)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.core.security import Principal, get_principal
from app.llm.keys import KeyService

router = APIRouter(prefix="/api/v1/llm-keys", tags=["llm-keys"])

Slot = Literal["main", "planning"]


class SaveKey(BaseModel):
    provider: str = Field(min_length=2, max_length=32)
    apiKey: str | None = Field(default=None, max_length=1000, description="Empty keeps the saved key")
    model: str | None = Field(default=None, max_length=200, description="Empty = the provider's default")
    endpoint: str | None = Field(default=None, max_length=500, description="Ollama only")


def _keys(request: Request) -> KeyService:
    keys = request.app.state.services.deps.keys
    if keys is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not available")
    return keys


@router.get("")
async def get_keys(request: Request, principal: Principal = Depends(get_principal)) -> dict:
    return await _keys(request).status(principal.user_id)


@router.put("/{slot}")
async def save_key(slot: Slot, body: SaveKey, request: Request, principal: Principal = Depends(get_principal)) -> dict:
    keys = _keys(request)
    if slot == "planning" and (await keys.db.llm_credentials(principal.user_id)).get("main") is None:
        raise HTTPException(422, "Add your main model first")
    try:
        await keys.save(principal.user_id, slot, body.provider.strip().lower(), body.apiKey, body.model, body.endpoint)
    except PermissionError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return await keys.status(principal.user_id)


@router.post("/{slot}/test")
async def test_key(slot: Slot, request: Request, principal: Principal = Depends(get_principal)) -> dict:
    return await _keys(request).test(principal.user_id, slot)


@router.delete("/{slot}", status_code=204)
async def delete_key(slot: Slot, request: Request, principal: Principal = Depends(get_principal)) -> Response:
    keys = _keys(request)
    await keys.remove(principal.user_id, slot)
    if slot == "main":  # the planning model only makes sense next to a main one
        await keys.remove(principal.user_id, "planning")
    return Response(status_code=204)
