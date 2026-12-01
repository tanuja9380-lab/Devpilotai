"""Tests for code parsing, static bug detection, and intelligence endpoints."""
import pytest


def test_python_parser_extracts_symbols():
    from app.intelligence.parser import parse_source_file

    sample = '''
import os
from pathlib import Path

class Calculator:
    """Simple calculator."""
    def add(self, a: int, b: int) -> int:
        return a + b

def helper_fn(x: str) -> str:
    return x.strip()
'''
    parsed = parse_source_file("calc.py", sample)
    assert parsed.language == "python"
    assert parsed.line_count > 5
    names = [s["name"] for s in parsed.symbols]
    assert "Calculator" in names
    assert "helper_fn" in names


def test_language_classification():
    from app.intelligence.parser import classify_file

    assert classify_file("src/main.py") == "source"
    assert classify_file("tests/test_app.py") == "test"
    assert classify_file("README.md") == "docs"


@pytest.mark.asyncio
async def test_analytics_overview_authenticated(client, auth_headers):
    res = await client.get("/api/v1/analytics/overview", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["connected_repositories"] == 0
    assert data["issues_detected"] == 0


@pytest.mark.asyncio
async def test_analytics_usage_authenticated(client, auth_headers):
    res = await client.get("/api/v1/analytics/usage", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["total_tokens"] == 0
    assert "token_breakdown_by_module" in data


@pytest.mark.asyncio
async def test_settings_roundtrip(client, auth_headers):
    get_res = await client.get("/api/v1/settings", headers=auth_headers)
    assert get_res.status_code == 200
    assert get_res.json()["preferred_ai_provider"] in ("gemini", "openai")

    patch_res = await client.patch(
        "/api/v1/settings",
        headers=auth_headers,
        json={"theme": "light", "preferred_ai_provider": "openai"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["theme"] == "light"
    assert patch_res.json()["preferred_ai_provider"] == "openai"


@pytest.mark.asyncio
async def test_conversations_crud(client, auth_headers):
    create_res = await client.post(
        "/api/v1/intelligence/conversations",
        headers=auth_headers,
        json={"title": "Architecture Q&A"},
    )
    assert create_res.status_code == 201
    conv_id = create_res.json()["id"]

    list_res = await client.get("/api/v1/intelligence/conversations", headers=auth_headers)
    assert list_res.status_code == 200
    assert any(c["id"] == conv_id for c in list_res.json())

    del_res = await client.delete(f"/api/v1/intelligence/conversations/{conv_id}", headers=auth_headers)
    assert del_res.status_code in (200, 204)


@pytest.mark.asyncio
async def test_chat_stream_success_and_midstream_error(client, auth_headers):
    """Verify SSE /chat/stream emits metadata/token/done and catches mid-stream errors gracefully."""
    from app.core.exceptions import ExternalServiceError
    from app.intelligence.llm_provider import EmbeddingResult, LLMProvider, set_llm_provider_override

    class FakeStreamProvider(LLMProvider):
        provider_name = "gemini"
        model_name = "fake"

        def __init__(self, fail_after_first: bool = False) -> None:
            self.fail_after_first = fail_after_first

        async def generate(self, prompt, **kwargs):
            raise NotImplementedError

        async def generate_structured(self, prompt, schema, **kwargs):
            raise NotImplementedError

        async def embed(self, texts):
            return EmbeddingResult(vectors=[], model="fake", provider="gemini")

        async def stream(self, prompt, **kwargs):
            yield "Hello "
            if self.fail_after_first:
                raise ExternalServiceError("gemini", "503 UNAVAILABLE")
            yield "world!"

    try:
        # 1. Success stream
        set_llm_provider_override(FakeStreamProvider(fail_after_first=False))
        res = await client.post(
            "/api/v1/intelligence/chat/stream",
            headers=auth_headers,
            json={"message": "How does auth work?"},
        )
        assert res.status_code == 200
        body = res.text
        assert "event: metadata" in body
        assert '"conversation_id"' in body
        assert "event: token" in body
        assert '"content": "Hello "' in body
        assert '"content": "world!"' in body
        assert "event: done" in body

        # 2. Mid-stream provider error emits SSE error instead of raising RuntimeError
        set_llm_provider_override(FakeStreamProvider(fail_after_first=True))
        err_res = await client.post(
            "/api/v1/intelligence/chat/stream",
            headers=auth_headers,
            json={"message": "Trigger error"},
        )
        assert err_res.status_code == 200
        err_body = err_res.text
        assert "event: token" in err_body
        assert "event: error" in err_body
        assert "503 UNAVAILABLE" in err_body
    finally:
        set_llm_provider_override(None)
