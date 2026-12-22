import time
from collections.abc import Mapping
from functools import lru_cache
from typing import TypeVar
from urllib.parse import urlparse

import httpx
import structlog
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings

logger = structlog.get_logger(__name__)
OutputModel = TypeVar("OutputModel", bound=BaseModel)


class LLMError(RuntimeError):
    pass


class LLMUnavailable(LLMError):
    pass


class LLMTimeout(LLMError):
    pass


class LLMResponseError(LLMError):
    pass


class OllamaService:
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_seconds: int = 120,
        connect_timeout_seconds: int = 3,
        num_ctx: int = 4096,
        keep_alive: str = "2m",
        max_prompt_chars: int = 16_000,
        client: httpx.Client | None = None,
    ) -> None:
        parsed_url = urlparse(base_url)
        if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
            raise ValueError("Ollama base URL must be an absolute HTTP or HTTPS URL.")
        if parsed_url.username or parsed_url.password:
            raise ValueError("Ollama base URL must not contain credentials.")
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._num_ctx = num_ctx
        self._keep_alive = keep_alive
        self._max_prompt_chars = max_prompt_chars
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(timeout_seconds, connect=connect_timeout_seconds)
        )

    @property
    def model_identifier(self) -> str:
        return self._model

    def validate_connection(self) -> dict[str, str | bool]:
        try:
            response = self._client.get(f"{self._base_url}/api/tags")
            response.raise_for_status()
            payload = response.json()
        except httpx.TimeoutException as error:
            raise LLMTimeout("Timed out while connecting to Ollama.") from error
        except (httpx.HTTPError, ValueError) as error:
            raise LLMUnavailable("Ollama is unavailable or returned an invalid response.") from error

        if not isinstance(payload, dict):
            raise LLMResponseError("Ollama model inventory has an invalid shape.")
        models = payload.get("models")
        if not isinstance(models, list):
            raise LLMResponseError("Ollama model inventory has an invalid shape.")
        available = any(
            isinstance(model, Mapping) and model.get("name") == self._model
            for model in models
        )
        return {"available": available, "model": self._model}

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        output_model: type[OutputModel],
    ) -> OutputModel:
        prompt_size = len(system_prompt) + len(user_prompt)
        if prompt_size > self._max_prompt_chars:
            raise LLMResponseError("Investigation prompt exceeds the configured size limit.")
        started = time.monotonic()
        try:
            response = self._client.post(
                f"{self._base_url}/api/chat",
                json={
                    "model": self._model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "format": output_model.model_json_schema(),
                    "stream": False,
                    "keep_alive": self._keep_alive,
                    "options": {"num_ctx": self._num_ctx, "temperature": 0, "seed": 17},
                },
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("message"), dict):
                raise TypeError("model response is missing its message")
            content = payload["message"]["content"]
            if not isinstance(content, str):
                raise TypeError("model content is not text")
            result = output_model.model_validate_json(content)
        except httpx.TimeoutException as error:
            logger.warning(
                "ollama structured inference timed out",
                model=self._model,
                output_schema=output_model.__name__,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
            raise LLMTimeout("Ollama inference timed out.") from error
        except httpx.HTTPError as error:
            logger.warning(
                "ollama structured inference request failed",
                model=self._model,
                output_schema=output_model.__name__,
                error_type=type(error).__name__,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
            raise LLMUnavailable("Ollama inference request failed.") from error
        except (ValueError, KeyError, TypeError, ValidationError) as error:
            logger.warning(
                "ollama structured inference returned invalid output",
                model=self._model,
                output_schema=output_model.__name__,
                error_type=type(error).__name__,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
            raise LLMResponseError("Ollama returned malformed or invalid structured output.") from error

        logger.info(
            "ollama structured inference completed",
            model=self._model,
            output_schema=output_model.__name__,
            duration_ms=round((time.monotonic() - started) * 1000),
            prompt_chars=prompt_size,
            prompt_tokens=payload.get("prompt_eval_count"),
            response_tokens=payload.get("eval_count"),
        )
        return result


@lru_cache
def get_ollama_service() -> OllamaService:
    settings = get_settings()
    return OllamaService(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout_seconds=settings.ollama_timeout_seconds,
        connect_timeout_seconds=settings.ollama_connect_timeout_seconds,
        num_ctx=settings.ollama_num_ctx,
        keep_alive=settings.ollama_keep_alive,
        max_prompt_chars=settings.ollama_max_prompt_chars,
    )
