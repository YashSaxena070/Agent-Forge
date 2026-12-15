"""Live preview of a generated static website, before it is deployed.

The web app shows the preview in a sandboxed iframe. A sandboxed document has an opaque origin, so
the browser does not send the session cookie with the requests it makes; the preview is authorised
by an HMAC-signed, expiring token in the URL path instead. Every response carries a CSP ``sandbox``
directive, so the generated code never runs with the AgentForge origin, even when the preview URL
is opened directly in a tab.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import mimetypes
import re
import secrets
import time
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from app.core.config import Settings

router = APIRouter(prefix="/api/v1/preview", tags=["preview"])

PREVIEW_CSP = "sandbox allow-scripts allow-forms allow-popups allow-modals"
PREVIEW_HEADERS = {
    "Content-Security-Policy": PREVIEW_CSP,
    # the token is in the URL: never send it to the third-party hosts a page links to or loads from
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "private, no-cache",
    "X-Robots-Tag": "noindex, nofollow",
}
_REWRITE_TYPES = {"text/html", "text/css"}
_ATTR_ROOT = re.compile(r"""(\s(?:href|src|action|poster)\s*=\s*)(["'])/(?!/)""", re.IGNORECASE)
_CSS_ROOT = re.compile(r"""(url\(\s*)(["']?)/(?!/)""", re.IGNORECASE)


def preview_key(settings: Settings) -> bytes:
    """Signing key: PREVIEW_SECRET, else derived from INTERNAL_API_TOKEN, else random for this process."""
    if settings.preview_secret:
        return hashlib.sha256(b"preview:" + settings.preview_secret.encode()).digest()
    if settings.internal_api_token:
        return hashlib.sha256(b"preview:" + settings.internal_api_token.encode()).digest()
    return secrets.token_bytes(32)


def _sig(key: bytes, run_id: str, expires: int) -> str:
    mac = hmac.new(key, f"{run_id}.{expires}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).rstrip(b"=").decode()


def sign(key: bytes, run_id: str, ttl_seconds: int, now: float | None = None) -> tuple[str, int]:
    expires = int((now if now is not None else time.time()) + ttl_seconds)
    return f"{run_id}.{expires}.{_sig(key, run_id, expires)}", expires


def verify(key: bytes, token: str, now: float | None = None) -> str | None:
    """Returns the run id for a valid, unexpired token."""
    try:
        run_id, expires_s, sig = token.rsplit(".", 2)
        expires = int(expires_s)
    except ValueError:
        return None
    if expires < (now if now is not None else time.time()):
        return None
    if not hmac.compare_digest(sig, _sig(key, run_id, expires)):
        return None
    return run_id


def rewrite_root_relative(text: str, rel_path: str, content_type: str) -> str:
    """Point root-relative URLs ("/css/a.css") at the preview root instead of the server root.

    The preview is served below a prefix, so "/menu" would leave it. Rewriting to a path relative
    to the current file keeps links, styles and images working at any depth.
    """
    depth = rel_path.count("/")
    prefix = "./" if depth == 0 else "../" * depth
    if content_type == "text/html":
        text = _ATTR_ROOT.sub(lambda m: f"{m.group(1)}{m.group(2)}{prefix}", text)
    return _CSS_ROOT.sub(lambda m: f"{m.group(1)}{m.group(2)}{prefix}", text)


def resolve_file(site_root: Path, rel_path: str) -> Path | None:
    """Maps a URL path below the preview root to a file, like the generated nginx config does."""
    if "\\" in rel_path or "\x00" in rel_path:
        return None
    pure = PurePosixPath(rel_path)
    if pure.is_absolute() or any(part.startswith(".") for part in pure.parts):
        return None  # also rejects ".." and hidden files
    if rel_path == "" or rel_path.endswith("/"):
        candidates = [f"{rel_path}index.html"]
    else:
        candidates = [rel_path, f"{rel_path}.html", f"{rel_path}/index.html"]
    root = site_root.resolve()
    for candidate in candidates:
        target = (root / candidate).resolve()
        if root in target.parents and target.is_file():
            return target
    return None


def _content_type(path: Path) -> str:
    guessed, _ = mimetypes.guess_type(path.name)
    if path.suffix == ".svg":
        guessed = "image/svg+xml"
    return guessed or "application/octet-stream"


async def _serve(request: Request, token: str, rel_path: str) -> Response:
    svc = request.app.state.services
    run_id = verify(request.app.state.preview_key, token)
    if not run_id:
        raise HTTPException(404, "This preview link has expired. Open the preview again from the run page.")
    run = await svc.db.get_run(run_id)
    if not run or run.stack != "static":
        raise HTTPException(404, "Preview not found")
    site_root = svc.settings.workspace_dir / run_id / "site"
    status = 200
    target = resolve_file(site_root, rel_path)
    if target is None:
        status = 404
        target = resolve_file(site_root, "404.html")
        if target is None:
            return Response("Not found", status_code=404, media_type="text/plain", headers=PREVIEW_HEADERS)
        # keep rel_path: the browser resolves the 404 page's links against the URL it asked for
    content_type = _content_type(target)
    body: bytes | str = target.read_bytes()
    if content_type in _REWRITE_TYPES:
        body = rewrite_root_relative(body.decode("utf-8", errors="replace"), rel_path, content_type)
        media_type = f"{content_type}; charset=utf-8"
    else:
        media_type = content_type
    return Response(body, status_code=status, media_type=media_type, headers=PREVIEW_HEADERS)


@router.get("/{token}", include_in_schema=False)
async def preview_root_redirect(token: str) -> Response:
    # relative Location: keeps whatever prefix the web app's proxy put in front of this path
    return RedirectResponse(f"{token}/", status_code=308, headers=PREVIEW_HEADERS)


@router.get("/{token}/{rel_path:path}")
async def preview_file(token: str, rel_path: str, request: Request) -> Response:
    return await _serve(request, token, rel_path)
