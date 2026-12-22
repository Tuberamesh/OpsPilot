import json
from typing import Literal

import httpx
import pytest
from pydantic import BaseModel

from app.agents.llm import (
    LLMResponseError,
    LLMTimeout,
    LLMUnavailable,
    OllamaService,
)


class ProbeOutput(BaseModel):
    status: Literal["ready"]
    note: str


def _service(handler) -> OllamaService:
    return OllamaService(
        base_url="http://ollama.test",
        model="qwen2.5:3b",
        timeout_seconds=2,
        connect_timeout_seconds=1,
        num_ctx=1024,
        keep_alive="1m",
        max_prompt_chars=2000,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_ollama_connection_and_structured_output_with_mock_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen2.5:3b"}]})
        body = json.loads(request.content)
        assert body["model"] == "qwen2.5:3b"
        assert body["stream"] is False
        assert body["options"]["temperature"] == 0
        return httpx.Response(
            200,
            json={
                "message": {"content": '{"status":"ready","note":"valid structured output"}'},
                "prompt_eval_count": 12,
                "eval_count": 5,
            },
        )

    service = _service(handler)
    assert service.validate_connection() == {"available": True, "model": "qwen2.5:3b"}
    result = service.generate_structured(
        system_prompt="Return a short readiness check.",
        user_prompt="Respond with status ready.",
        output_model=ProbeOutput,
    )
    assert result == ProbeOutput(status="ready", note="valid structured output")


def test_ollama_connection_failure_timeout_and_invalid_output() -> None:
    unavailable = _service(
        lambda _request: (_ for _ in ()).throw(httpx.ConnectError("unavailable"))
    )
    with pytest.raises(LLMUnavailable):
        unavailable.validate_connection()

    timeout = _service(
        lambda _request: (_ for _ in ()).throw(httpx.ReadTimeout("timed out"))
    )
    with pytest.raises(LLMTimeout):
        timeout.generate_structured(
            system_prompt="system",
            user_prompt="user",
            output_model=ProbeOutput,
        )

    invalid = _service(
        lambda _request: httpx.Response(
            200,
            json={"message": {"content": '{"status":"unknown","note":"bad status"}'}},
        )
    )
    with pytest.raises(LLMResponseError):
        invalid.generate_structured(
            system_prompt="system",
            user_prompt="user",
            output_model=ProbeOutput,
        )


@pytest.mark.integration
def test_real_local_qwen25_3b_structured_response() -> None:
    service = OllamaService(
        base_url="http://127.0.0.1:11434",
        model="qwen2.5:3b",
        timeout_seconds=180,
        connect_timeout_seconds=3,
        num_ctx=1024,
        keep_alive="2m",
        max_prompt_chars=2000,
    )
    try:
        availability = service.validate_connection()
    except (LLMTimeout, LLMUnavailable) as error:
        pytest.skip(f"Local Ollama server is not available: {type(error).__name__}")
    if not availability["available"]:
        pytest.skip("qwen2.5:3b is not installed in the local Ollama server.")

    result = service.generate_structured(
        system_prompt="Return only the requested structured readiness result.",
        user_prompt='For the harmless probe {"component":"local-model"}, return status "ready".',
        output_model=ProbeOutput,
    )

    assert result.status == "ready"
    assert result.note
