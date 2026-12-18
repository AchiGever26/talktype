"""Sign in with ChatGPT: use a ChatGPT Plus/Pro plan for AI rewrite — no API key.

Implements OpenAI's documented flow for open-source clients
(https://developers.openai.com/siwc/, "ChatGPT plan usage"):

- OAuth 2.0 authorization-code + PKCE against auth.openai.com, with dynamic
  client registration: the first authorize request uses
  client_id="dynamic_agent_client" and the callback issues this install its
  own client_id (oaiapp_...), which is persisted and reused. No dashboard
  registration, no secret, no API key.
- The browser redirects to a loopback listener on 127.0.0.1 (port 1455 when
  free, otherwise an ephemeral port) at /auth/callback.
- Access tokens last 1 hour; the refresh token rotates on every refresh and
  lasts 30 days from its last use. Refreshes are serialized with a lock.
- Everything is stored in one JSON file under %APPDATA%\\TalkType. The ID
  token arrives directly from the token endpoint over TLS (not via the
  browser redirect), so claims are parsed for identity/expiry rather than
  re-verified against JWKS.

The user can disconnect TalkType at any time at chatgpt.com/settings; there is
no webhook — we notice when a refresh or request fails and ask to sign in again.
"""

import base64
import hashlib
import http.server
import json
import logging
import secrets
import threading
import time
import urllib.parse
import uuid
import webbrowser
from pathlib import Path

import httpx

from talktype import paths

log = logging.getLogger(__name__)

AUTHORIZE_URL = "https://auth.openai.com/api/accounts/authorize"
TOKEN_URL = "https://auth.openai.com/api/accounts/oauth/token"
OPENID_CONFIG_URL = "https://auth.openai.com/.well-known/openid-configuration"
DYNAMIC_CLIENT_ID = "dynamic_agent_client"
RESOURCE = "https://api.openai.com/v1"
SCOPE = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
REQUIRED_SCOPE = "chatgpt.tokens.use.direct"
CALLBACK_PATH = "/auth/callback"
PREFERRED_PORT = 1455
SIGN_IN_TIMEOUT = 240  # seconds to wait for the browser round-trip
REFRESH_MARGIN = 300  # refresh when less than 5 minutes remain

_refresh_lock = threading.Lock()


def auth_file() -> Path:
    return paths.app_data_dir() / "chatgpt_auth.json"


def _load() -> dict:
    try:
        if auth_file().exists():
            return json.loads(auth_file().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        log.exception("Failed to read ChatGPT auth state")
    return {}


def _save(state: dict) -> None:
    path = auth_file()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(path)


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _jwt_claims(token: str) -> dict:
    """Claims of a JWT received directly from the token endpoint over TLS."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload))
    except Exception:
        return {}


def signed_in() -> bool:
    state = _load()
    return bool(state.get("refresh_token"))


def account_label() -> str:
    """Email (or subject id) of the signed-in ChatGPT account, or ''."""
    state = _load()
    return state.get("email") or state.get("sub") or ""


def _host_id(state: dict) -> str:
    # Stable, opaque, per-machine id; docs allow urn:uuid:<uuidv4>.
    if not state.get("host_id"):
        state["host_id"] = f"urn:uuid:{uuid.uuid4()}"
    return state["host_id"]


class _Callback(http.server.BaseHTTPRequestHandler):
    result: dict = {}

    def do_GET(self):  # noqa: N802 - http.server API
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != CALLBACK_PATH:
            self.send_response(404)
            self.end_headers()
            return
        type(self).result = dict(urllib.parse.parse_qsl(parsed.query))
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(
            b"<html><body style='font-family:sans-serif'><h2>TalkType is connected"
            b" to ChatGPT.</h2><p>You can close this tab and return to TalkType."
            b"</p></body></html>"
        )

    def log_message(self, *args):  # silence request logging
        pass


def _start_listener() -> tuple[http.server.HTTPServer, int]:
    for port in (PREFERRED_PORT, 0):
        try:
            server = http.server.HTTPServer(("127.0.0.1", port), _Callback)
            return server, server.server_address[1]
        except OSError:
            continue
    raise RuntimeError("No free loopback port for the sign-in callback")


def sign_in() -> str:
    """Run the browser sign-in; block until done. Returns the account label.

    Call from a worker thread (never the UI thread). Raises on failure.
    """
    state = _load()
    host_id = _host_id(state)
    client_id = state.get("client_id") or DYNAMIC_CLIENT_ID

    verifier = _b64url(secrets.token_bytes(48))
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    oauth_state = _b64url(secrets.token_bytes(24))
    nonce = _b64url(secrets.token_bytes(24))

    _Callback.result = {}
    server, port = _start_listener()
    redirect_uri = f"http://127.0.0.1:{port}{CALLBACK_PATH}"
    params = {
        "response_type": "code",
        "client_id": client_id,
        "ext_agent_host_id": host_id,
        "redirect_uri": redirect_uri,
        "scope": SCOPE,
        "resource": RESOURCE,
        "state": oauth_state,
        "nonce": nonce,
        "code_challenge_method": "S256",
        "code_challenge": challenge,
    }
    if client_id == DYNAMIC_CLIENT_ID:
        params["agent_name_hint"] = "TalkType"

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        webbrowser.open(f"{AUTHORIZE_URL}?{urllib.parse.urlencode(params)}")
        deadline = time.monotonic() + SIGN_IN_TIMEOUT
        while time.monotonic() < deadline and not _Callback.result:
            time.sleep(0.3)
        result = _Callback.result
    finally:
        server.shutdown()
        server.server_close()

    if not result:
        raise TimeoutError("Sign-in timed out — the browser window was not completed.")
    if "error" in result:
        raise RuntimeError(f"Sign-in was declined: {result.get('error')}")
    if result.get("state") != oauth_state:
        raise RuntimeError("Sign-in failed a security check (state mismatch).")

    issued_client = result.get("client_id") or state.get("client_id")
    if state.get("client_id") and issued_client != state["client_id"]:
        raise RuntimeError("Sign-in returned an unexpected client identity.")
    if not issued_client or issued_client == DYNAMIC_CLIENT_ID:
        raise RuntimeError("Sign-in did not issue a client registration.")

    resp = httpx.post(
        TOKEN_URL,
        data={
            "grant_type": "authorization_code",
            "client_id": issued_client,
            "code": result.get("code", ""),
            "code_verifier": verifier,
            "redirect_uri": redirect_uri,
            "resource": RESOURCE,
        },
        timeout=30.0,
    )
    resp.raise_for_status()
    tokens = resp.json()

    granted = tokens.get("scope", "")
    if REQUIRED_SCOPE not in granted.split():
        raise RuntimeError(
            "Your ChatGPT account did not grant plan usage to TalkType "
            "(Plus/Pro required). You can use an API key instead."
        )

    claims = _jwt_claims(tokens.get("id_token", ""))
    state.update(
        client_id=issued_client,
        access_token=tokens["access_token"],
        refresh_token=tokens["refresh_token"],
        expires_at=int(time.time()) + int(tokens.get("expires_in", 3600)),
        sub=claims.get("sub", ""),
        email=claims.get("email", ""),
    )
    _save(state)
    log.info("Signed in with ChatGPT as %s", state.get("email") or state.get("sub"))
    return account_label()


def get_access_token() -> str:
    """A valid access token, refreshed if needed; '' when not signed in."""
    with _refresh_lock:
        state = _load()
        if not state.get("refresh_token"):
            return ""
        if state.get("access_token") and state.get("expires_at", 0) - REFRESH_MARGIN > time.time():
            return state["access_token"]
        try:
            resp = httpx.post(
                TOKEN_URL,
                data={
                    "grant_type": "refresh_token",
                    "client_id": state.get("client_id", ""),
                    "refresh_token": state["refresh_token"],
                    "resource": RESOURCE,
                },
                timeout=30.0,
            )
            resp.raise_for_status()
            tokens = resp.json()
        except Exception:
            log.exception("ChatGPT token refresh failed")
            return ""
        state["access_token"] = tokens.get("access_token", "")
        # The refresh token rotates: always keep the newest one.
        if tokens.get("refresh_token"):
            state["refresh_token"] = tokens["refresh_token"]
        state["expires_at"] = int(time.time()) + int(tokens.get("expires_in", 3600))
        _save(state)
        return state["access_token"]


def pick_default_model(refresh: bool = False) -> str:
    """Ask /v1/models which models this account may use; prefer a small one.

    Cached in the auth file so rewrites don't re-query per dictation."""
    state = _load()
    if not refresh and state.get("default_model"):
        return state["default_model"]
    token = get_access_token()
    if not token:
        return ""
    try:
        resp = httpx.get(
            "https://api.openai.com/v1/models",
            headers={"Authorization": f"Bearer {token}"},
            timeout=15.0,
        )
        resp.raise_for_status()
        data = resp.json()
        models = data.get("models") or data.get("data") or []
        slugs = [
            m.get("slug") or m.get("id", "")
            for m in models
            if m.get("visibility", "list") == "list"
        ]
        slugs = [s for s in slugs if s]
        if not slugs:
            return ""
        chosen = next((s for s in slugs if "mini" in s or "lite" in s), slugs[0])
        state = _load()
        state["default_model"] = chosen
        _save(state)
        return chosen
    except Exception:
        log.exception("Could not list ChatGPT plan models")
        return ""


def sign_out() -> None:
    state = _load()
    refresh = state.get("refresh_token")
    client_id = state.get("client_id")
    if refresh and client_id:
        try:
            config = httpx.get(OPENID_CONFIG_URL, timeout=15.0).json()
            revoke = config.get("revocation_endpoint")
            if revoke:
                httpx.post(
                    revoke,
                    data={
                        "token": refresh,
                        "token_type_hint": "refresh_token",
                        "client_id": client_id,
                    },
                    timeout=15.0,
                )
        except Exception:
            log.exception("Token revocation failed (clearing local state anyway)")
    # Keep client_id and host_id: re-auth with the same registration is the
    # documented path. Drop every credential.
    for key in ("access_token", "refresh_token", "expires_at", "sub", "email", "default_model"):
        state.pop(key, None)
    _save(state)
