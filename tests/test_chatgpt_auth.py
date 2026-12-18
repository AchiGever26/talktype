import base64
import json
import time

import pytest

from talktype import chatgpt_auth, cleanup_llm
from talktype.config import Settings


@pytest.fixture
def auth_path(tmp_path, monkeypatch):
    path = tmp_path / "chatgpt_auth.json"
    monkeypatch.setattr(chatgpt_auth, "auth_file", lambda: path)
    return path


def _fake_jwt(claims: dict) -> str:
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return f"h.{body}.s"


def test_signed_out_by_default(auth_path):
    assert chatgpt_auth.signed_in() is False
    assert chatgpt_auth.account_label() == ""
    assert chatgpt_auth.get_access_token() == ""


def test_jwt_claims_parsing():
    claims = chatgpt_auth._jwt_claims(_fake_jwt({"sub": "u1", "email": "a@b.c"}))
    assert claims == {"sub": "u1", "email": "a@b.c"}
    assert chatgpt_auth._jwt_claims("garbage") == {}


def test_state_roundtrip_and_sign_out_keeps_registration(auth_path, monkeypatch):
    chatgpt_auth._save(
        {
            "client_id": "oaiapp_123",
            "host_id": "urn:uuid:x",
            "access_token": "at",
            "refresh_token": "rt",
            "expires_at": int(time.time()) + 3600,
            "email": "a@b.c",
            "default_model": "gpt-mini",
        }
    )
    assert chatgpt_auth.signed_in() is True
    assert chatgpt_auth.account_label() == "a@b.c"
    assert chatgpt_auth.get_access_token() == "at"  # fresh: no refresh call needed

    monkeypatch.setattr(chatgpt_auth.httpx, "get", lambda *a, **k: (_ for _ in ()).throw(RuntimeError))
    monkeypatch.setattr(chatgpt_auth.httpx, "post", lambda *a, **k: (_ for _ in ()).throw(RuntimeError))
    chatgpt_auth.sign_out()  # revocation fails soft; local state must still clear
    state = chatgpt_auth._load()
    assert not chatgpt_auth.signed_in()
    assert state["client_id"] == "oaiapp_123"  # registration survives sign-out
    assert state["host_id"] == "urn:uuid:x"
    assert "refresh_token" not in state and "default_model" not in state


def test_expired_token_refreshes_and_rotates(auth_path, monkeypatch):
    chatgpt_auth._save(
        {
            "client_id": "oaiapp_123",
            "access_token": "old",
            "refresh_token": "rt1",
            "expires_at": int(time.time()) - 10,
        }
    )

    class Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"access_token": "new", "refresh_token": "rt2", "expires_in": 3600}

    captured = {}

    def fake_post(url, data=None, timeout=None):
        captured.update(url=url, data=data)
        return Resp()

    monkeypatch.setattr(chatgpt_auth.httpx, "post", fake_post)
    assert chatgpt_auth.get_access_token() == "new"
    assert captured["data"]["grant_type"] == "refresh_token"
    assert captured["data"]["refresh_token"] == "rt1"
    state = chatgpt_auth._load()
    assert state["refresh_token"] == "rt2"  # rotating refresh token kept


def test_rewrite_routes_chatgpt(monkeypatch):
    monkeypatch.setattr(chatgpt_auth, "get_access_token", lambda: "tok")
    calls = {}

    def fake_plan(token, model, instructions, text):
        calls.update(token=token, model=model, text=text)
        return "clean"

    monkeypatch.setattr(cleanup_llm, "_chatgpt_plan", fake_plan)
    settings = Settings(llm_enabled=True, llm_provider="chatgpt", llm_model="gpt-x")
    assert cleanup_llm.rewrite("um hello", settings) == "clean"
    assert calls["token"] == "tok" and calls["model"] == "gpt-x"


def test_rewrite_chatgpt_not_signed_in_falls_back(monkeypatch):
    monkeypatch.setattr(chatgpt_auth, "get_access_token", lambda: "")
    settings = Settings(llm_enabled=True, llm_provider="chatgpt")
    assert cleanup_llm.rewrite("hello", settings) == "hello"


def test_chatgpt_plan_sse_parsing(monkeypatch):
    lines = [
        'data: {"type":"response.output_text.delta","delta":"Hello"}',
        'data: {"type":"response.output_text.delta","delta":" world"}',
        'data: {"type":"response.completed"}',
    ]

    class FakeStream:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def raise_for_status(self):
            pass

        def iter_lines(self):
            return iter(lines)

    sent = {}

    def fake_stream(*a, **k):
        sent.update(k.get("json", {}))
        return FakeStream()

    monkeypatch.setattr(cleanup_llm.httpx, "stream", fake_stream)
    out = cleanup_llm._chatgpt_plan("tok", "gpt-x", "rewrite", "text")
    assert out == "Hello world"
    # The plan endpoint rejects a plain string ("Input must be a list").
    assert isinstance(sent["input"], list)
    assert sent["input"][0]["content"][0]["text"] == "text"
    assert sent["store"] is False and sent["stream"] is True


def test_chatgpt_plan_incomplete_stream_raises(monkeypatch):
    lines = ['data: {"type":"response.output_text.delta","delta":"Hi"}']

    class FakeStream:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def raise_for_status(self):
            pass

        def iter_lines(self):
            return iter(lines)

    monkeypatch.setattr(cleanup_llm.httpx, "stream", lambda *a, **k: FakeStream())
    with pytest.raises(RuntimeError):
        cleanup_llm._chatgpt_plan("tok", "gpt-x", "rewrite", "text")
