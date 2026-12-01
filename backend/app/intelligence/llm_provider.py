"""AI provider abstraction for Gemini and OpenAI (chat, structured JSON, streaming, embeddings)."""

from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
import json
import logging
from typing import Any, TypeVar

from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.exceptions import ExternalServiceError, IntegrationNotConfiguredError

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


@dataclass
class LLMResponse:
    content: str
    model: str
    provider: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost_usd: float = 0.0
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class EmbeddingResult:
    vectors: list[list[float]]
    model: str
    provider: str


def estimate_token_cost(prompt_tokens: int, completion_tokens: int, settings: Settings) -> float:
    """Compute estimated USD cost from configured per-1M token pricing."""
    in_cost = (prompt_tokens / 1_000_000) * settings.ai_input_cost_per_1m_usd
    out_cost = (completion_tokens / 1_000_000) * settings.ai_output_cost_per_1m_usd
    return round(in_cost + out_cost, 6)


class LLMProvider(ABC):
    """Abstract interface for AI providers."""

    provider_name: str
    model_name: str

    @abstractmethod
    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        ...

    @abstractmethod
    async def generate_structured(
        self,
        prompt: str,
        schema: type[T],
        *,
        system_prompt: str | None = None,
        temperature: float = 0.1,
    ) -> tuple[T, LLMResponse]:
        ...

    @abstractmethod
    async def stream(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.2,
    ) -> AsyncGenerator[str, None]:
        ...

    @abstractmethod
    async def embed(self, texts: list[str]) -> EmbeddingResult:
        ...


class GeminiProvider(LLMProvider):
    """Google Gemini API implementation via google-genai SDK."""

    provider_name = "gemini"
    _FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash")

    def __init__(self, api_key: str, model: str, embedding_model: str, settings: Settings) -> None:
        from google import genai
        from google.genai import types

        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=45_000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        self.model_name = model
        self.embedding_model = embedding_model
        self.settings = settings

    def _candidate_models(self) -> list[str]:
        seen: list[str] = []
        for m in (self.model_name, *self._FALLBACK_MODELS):
            if m and m not in seen:
                seen.append(m)
        return seen

    @staticmethod
    def _is_retryable_model_error(exc: Exception) -> bool:
        msg = str(exc)
        return any(
            marker in msg
            for marker in ("503", "UNAVAILABLE", "404", "NOT_FOUND", "429", "RESOURCE_EXHAUSTED")
        )

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        from google.genai import types

        config = types.GenerateContentConfig(
            temperature=temperature,
            max_output_tokens=max_tokens,
            system_instruction=system_prompt,
        )
        last_exc: Exception | None = None
        used_model = self.model_name
        resp = None
        for candidate in self._candidate_models():
            try:
                resp = await self.client.aio.models.generate_content(
                    model=candidate,
                    contents=prompt,
                    config=config,
                )
                used_model = candidate
                break
            except Exception as exc:
                last_exc = exc
                if self._is_retryable_model_error(exc):
                    logger.warning("Gemini model %s unavailable (%s); trying fallback", candidate, exc)
                    continue
                raise ExternalServiceError("gemini", f"Gemini generation failed: {exc}") from exc

        if resp is None:
            raise ExternalServiceError("gemini", f"Gemini generation failed: {last_exc}") from last_exc

        usage = getattr(resp, "usage_metadata", None)
        p_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        c_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        return LLMResponse(
            content=resp.text or "",
            model=used_model,
            provider=self.provider_name,
            prompt_tokens=p_tokens,
            completion_tokens=c_tokens,
            estimated_cost_usd=estimate_token_cost(p_tokens, c_tokens, self.settings),
        )

    async def generate_structured(
        self,
        prompt: str,
        schema: type[T],
        *,
        system_prompt: str | None = None,
        temperature: float = 0.1,
    ) -> tuple[T, LLMResponse]:
        from google.genai import types

        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_prompt,
            response_mime_type="application/json",
            response_schema=schema,
        )
        last_exc: Exception | None = None
        used_model = self.model_name
        resp = None
        for candidate in self._candidate_models():
            try:
                resp = await self.client.aio.models.generate_content(
                    model=candidate,
                    contents=prompt,
                    config=config,
                )
                used_model = candidate
                break
            except Exception as exc:
                last_exc = exc
                if self._is_retryable_model_error(exc):
                    logger.warning("Gemini model %s unavailable (%s); trying fallback", candidate, exc)
                    continue
                raise ExternalServiceError("gemini", f"Gemini structured generation failed: {exc}") from exc

        if resp is None:
            raise ExternalServiceError("gemini", f"Gemini structured generation failed: {last_exc}") from last_exc

        text = resp.text or "{}"
        parsed = schema.model_validate_json(text)
        usage = getattr(resp, "usage_metadata", None)
        p_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        c_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        llm_resp = LLMResponse(
            content=text,
            model=used_model,
            provider=self.provider_name,
            prompt_tokens=p_tokens,
            completion_tokens=c_tokens,
            estimated_cost_usd=estimate_token_cost(p_tokens, c_tokens, self.settings),
        )
        return parsed, llm_resp

    async def stream(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.2,
    ) -> AsyncGenerator[str, None]:
        from google.genai import types

        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_prompt,
        )
        last_exc: Exception | None = None
        for candidate in self._candidate_models():
            yielded_any = False
            try:
                async for chunk in await self.client.aio.models.generate_content_stream(
                    model=candidate,
                    contents=prompt,
                    config=config,
                ):
                    if chunk.text:
                        yielded_any = True
                        yield chunk.text
                return
            except Exception as exc:
                last_exc = exc
                if not yielded_any and self._is_retryable_model_error(exc):
                    logger.warning("Gemini stream model %s unavailable (%s); trying fallback", candidate, exc)
                    continue
                raise ExternalServiceError("gemini", f"Gemini streaming failed: {exc}") from exc

        raise ExternalServiceError("gemini", f"Gemini streaming failed: {last_exc}") from last_exc

    async def embed(self, texts: list[str]) -> EmbeddingResult:
        from google.genai import types

        if not texts:
            return EmbeddingResult(vectors=[], model=self.embedding_model, provider=self.provider_name)
        vectors: list[list[float]] = []
        model_to_use = self.embedding_model
        embed_cfg = types.EmbedContentConfig(output_dimensionality=self.settings.embedding_dimensions)
        try:
            for i in range(0, len(texts), 50):
                batch = texts[i : i + 50]
                try:
                    resp = await self.client.aio.models.embed_content(
                        model=model_to_use,
                        contents=batch,
                        config=embed_cfg,
                    )
                except Exception as exc:
                    if model_to_use != "gemini-embedding-001" and self._is_retryable_model_error(exc):
                        model_to_use = "gemini-embedding-001"
                        resp = await self.client.aio.models.embed_content(
                            model=model_to_use,
                            contents=batch,
                            config=embed_cfg,
                        )
                    else:
                        raise
                for emb in resp.embeddings:
                    vectors.append([float(v) for v in emb.values])
        except Exception as exc:
            raise ExternalServiceError("gemini", f"Gemini embedding failed: {exc}") from exc

        return EmbeddingResult(
            vectors=vectors,
            model=model_to_use,
            provider=self.provider_name,
        )


class OpenAIProvider(LLMProvider):
    """OpenAI API implementation via openai AsyncOpenAI client."""

    provider_name = "openai"

    def __init__(self, api_key: str, model: str, embedding_model: str, settings: Settings) -> None:
        from openai import AsyncOpenAI

        self.client = AsyncOpenAI(api_key=api_key)
        self.model_name = model
        self.embedding_model = embedding_model or "text-embedding-3-small"
        self.settings = settings

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            resp = await self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except Exception as exc:
            raise ExternalServiceError("openai", f"OpenAI generation failed: {exc}") from exc

        content = resp.choices[0].message.content or ""
        p_tokens = int(resp.usage.prompt_tokens if resp.usage else 0)
        c_tokens = int(resp.usage.completion_tokens if resp.usage else 0)
        return LLMResponse(
            content=content,
            model=self.model_name,
            provider=self.provider_name,
            prompt_tokens=p_tokens,
            completion_tokens=c_tokens,
            estimated_cost_usd=estimate_token_cost(p_tokens, c_tokens, self.settings),
        )

    async def generate_structured(
        self,
        prompt: str,
        schema: type[T],
        *,
        system_prompt: str | None = None,
        temperature: float = 0.1,
    ) -> tuple[T, LLMResponse]:
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        augmented_system = (
            f"{system_prompt or ''}\nReturn ONLY valid JSON matching this schema:\n{schema_json}"
        ).strip()
        messages = [
            {"role": "system", "content": augmented_system},
            {"role": "user", "content": prompt},
        ]
        try:
            resp = await self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                temperature=temperature,
                response_format={"type": "json_object"},
            )
        except Exception as exc:
            raise ExternalServiceError("openai", f"OpenAI structured generation failed: {exc}") from exc

        text = resp.choices[0].message.content or "{}"
        parsed = schema.model_validate_json(text)
        p_tokens = int(resp.usage.prompt_tokens if resp.usage else 0)
        c_tokens = int(resp.usage.completion_tokens if resp.usage else 0)
        return parsed, LLMResponse(
            content=text,
            model=self.model_name,
            provider=self.provider_name,
            prompt_tokens=p_tokens,
            completion_tokens=c_tokens,
            estimated_cost_usd=estimate_token_cost(p_tokens, c_tokens, self.settings),
        )

    async def stream(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.2,
    ) -> AsyncGenerator[str, None]:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            stream_resp = await self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                temperature=temperature,
                stream=True,
            )
            async for chunk in stream_resp:
                delta = chunk.choices[0].delta.content if chunk.choices else None
                if delta:
                    yield delta
        except Exception as exc:
            raise ExternalServiceError("openai", f"OpenAI streaming failed: {exc}") from exc

    async def embed(self, texts: list[str]) -> EmbeddingResult:
        if not texts:
            return EmbeddingResult(vectors=[], model=self.embedding_model, provider=self.provider_name)
        model = "text-embedding-3-small" if "text-embedding-004" in self.embedding_model else self.embedding_model
        try:
            resp = await self.client.embeddings.create(
                model=model,
                input=texts,
                dimensions=self.settings.embedding_dimensions,
            )
            vectors = [[float(v) for v in item.embedding] for item in resp.data]
        except Exception as exc:
            raise ExternalServiceError("openai", f"OpenAI embedding failed: {exc}") from exc

        return EmbeddingResult(vectors=vectors, model=model, provider=self.provider_name)


_OVERRIDE_PROVIDER: LLMProvider | None = None


def set_llm_provider_override(provider: LLMProvider | None) -> None:
    """Explicit test hook for injecting a mocked LLMProvider in unit/integration tests."""
    global _OVERRIDE_PROVIDER
    _OVERRIDE_PROVIDER = provider


def get_llm_provider(preferred_provider: str | None = None) -> LLMProvider:
    """Resolve the active configured LLMProvider or raise IntegrationNotConfiguredError."""
    if _OVERRIDE_PROVIDER is not None:
        return _OVERRIDE_PROVIDER

    settings = get_settings()
    provider = preferred_provider or settings.ai_provider

    if provider == "gemini":
        if not settings.gemini_api_key.strip():
            raise IntegrationNotConfiguredError(
                "ai_provider",
                "Gemini AI provider is selected but GEMINI_API_KEY is not configured in the environment.",
            )
        return GeminiProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            embedding_model=settings.embedding_model,
            settings=settings,
        )

    if provider == "openai":
        if not settings.openai_api_key.strip():
            raise IntegrationNotConfiguredError(
                "ai_provider",
                "OpenAI provider is selected but OPENAI_API_KEY is not configured in the environment.",
            )
        return OpenAIProvider(
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            embedding_model=settings.embedding_model,
            settings=settings,
        )

    raise IntegrationNotConfiguredError(
        "ai_provider",
        "No AI provider is configured. Set AI_PROVIDER and GEMINI_API_KEY or OPENAI_API_KEY.",
    )
