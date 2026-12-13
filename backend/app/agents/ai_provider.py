"""Configurable AI inference provider client (Hugging Face and compatible endpoints)."""

import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

DEFAULT_HF_MODEL = "Qwen/Qwen2.5-Coder-7B-Instruct"
DEFAULT_HF_API_URL = "https://router.huggingface.co/v1/chat/completions"


class AIProviderUnavailableError(RuntimeError):
    """Raised when the configured inference provider cannot be reached or is unconfigured."""


class AIResponseValidationError(ValueError):
    """Raised when an AI provider returns malformed or schema-invalid output."""


@dataclass(frozen=True)
class AIConfig:
    enabled: bool
    provider: str
    model: str
    api_url: str
    api_token: str
    timeout_seconds: float
    max_requests_per_notebook: int
    max_tokens: int
    allow_external_by_default: bool

    @property
    def is_configured(self) -> bool:
        return (
            self.enabled
            and self.provider in {"huggingface", "openai_compatible"}
            and bool(self.api_token.strip())
            and bool(self.model.strip())
        )

    def public_status(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "provider": self.provider if self.enabled else "disabled",
            "model": self.model,
            "configured": self.is_configured,
            "allow_external_by_default": self.allow_external_by_default,
            "max_requests_per_notebook": self.max_requests_per_notebook,
        }


def load_ai_config() -> AIConfig:
    """Read AI configuration from environment variables without exposing secrets."""
    enabled = os.environ.get("CODETRACE_AI_ENABLED", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    provider = os.environ.get("CODETRACE_AI_PROVIDER", "huggingface").strip().lower()
    model = os.environ.get("CODETRACE_HF_MODEL", DEFAULT_HF_MODEL).strip() or DEFAULT_HF_MODEL
    api_url = (
        os.environ.get("CODETRACE_HF_API_URL", DEFAULT_HF_API_URL).strip()
        or DEFAULT_HF_API_URL
    )
    api_token = (
        os.environ.get("CODETRACE_HF_API_TOKEN")
        or os.environ.get("HF_TOKEN")
        or os.environ.get("HUGGINGFACEHUB_API_TOKEN")
        or ""
    ).strip()
    try:
        timeout_seconds = max(3.0, min(60.0, float(os.environ.get("CODETRACE_AI_TIMEOUT_SECONDS", "25"))))
    except ValueError:
        timeout_seconds = 25.0
    try:
        max_requests = max(1, min(200, int(os.environ.get("CODETRACE_AI_MAX_REQUESTS_PER_NOTEBOOK", "30"))))
    except ValueError:
        max_requests = 30
    try:
        max_tokens = max(128, min(2048, int(os.environ.get("CODETRACE_AI_MAX_TOKENS", "900"))))
    except ValueError:
        max_tokens = 900
    allow_external_by_default = (
        os.environ.get("CODETRACE_AI_ALLOW_EXTERNAL", "false").strip().lower()
        in {"1", "true", "yes", "on"}
    )
    return AIConfig(
        enabled=enabled,
        provider=provider,
        model=model,
        api_url=api_url,
        api_token=api_token,
        timeout_seconds=timeout_seconds,
        max_requests_per_notebook=max_requests,
        max_tokens=max_tokens,
        allow_external_by_default=allow_external_by_default,
    )


class AgentInferenceProvider(Protocol):
    """Provider-neutral async JSON completion interface."""

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]:
        ...


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from model text, tolerating fenced markdown blocks."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as error:
        raise AIResponseValidationError("Model output was not valid JSON.") from error
    if not isinstance(parsed, dict):
        raise AIResponseValidationError("Model output JSON must be an object.")
    return parsed


class HuggingFaceInferenceProvider:
    """Calls Hugging Face Inference/Router or any OpenAI-compatible chat endpoint."""

    def __init__(self, config: AIConfig) -> None:
        self.config = config

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]:
        if not self.config.is_configured:
            raise AIProviderUnavailableError(
                "Hugging Face inference provider is not configured with an API token."
            )
        headers = {
            "Authorization": f"Bearer {self.config.api_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "max_tokens": self.config.max_tokens,
        }
        try:
            async with httpx.AsyncClient(timeout=self.config.timeout_seconds) as client:
                response = await client.post(
                    self.config.api_url,
                    headers=headers,
                    json=payload,
                )
        except httpx.TimeoutException as error:
            raise AIProviderUnavailableError(
                "The configured Hugging Face inference provider timed out."
            ) from error
        except httpx.RequestError as error:
            raise AIProviderUnavailableError(
                "The configured Hugging Face inference provider could not be reached."
            ) from error

        if response.status_code in {401, 403}:
            raise AIProviderUnavailableError(
                "The configured inference credentials were rejected by the provider."
            )
        if response.status_code == 429:
            raise AIProviderUnavailableError(
                "The inference provider rate limit was reached."
            )
        if response.status_code >= 400:
            raise AIProviderUnavailableError(
                f"The inference provider returned HTTP {response.status_code}."
            )

        try:
            body = response.json()
        except ValueError as error:
            raise AIResponseValidationError(
                "The inference provider returned non-JSON HTTP content."
            ) from error

        text = ""
        if isinstance(body, dict) and isinstance(body.get("choices"), list) and body["choices"]:
            first = body["choices"][0]
            if isinstance(first, dict):
                message = first.get("message", {})
                if isinstance(message, dict):
                    text = str(message.get("content", ""))
        elif isinstance(body, list) and body and isinstance(body[0], dict):
            text = str(body[0].get("generated_text", ""))
        elif isinstance(body, dict) and isinstance(body.get("generated_text"), str):
            text = body["generated_text"]

        if not text.strip():
            raise AIResponseValidationError(
                "The inference provider returned an empty response."
            )
        return extract_json_object(text)
