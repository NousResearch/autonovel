"""Shared LLM provider configuration for the autonovel pipeline.

The pipeline talks to Anthropic Messages API compatible endpoints.  In addition
to the default Anthropic provider, MiniMax is supported through its
Anthropic-compatible gateway, with separate global (English) and China
endpoints.

Configuration is resolved from environment variables (loaded from ``.env``):

* ``AUTONOVEL_PROVIDER``  – ``anthropic`` (default) or ``minimax``.
* ``AUTONOVEL_REGION``    – ``global_en`` (default) or ``cn_zh``.  Only the
  MiniMax provider distinguishes regional endpoints.
* ``AUTONOVEL_API_BASE_URL`` – explicit override of the API base URL.
* ``ANTHROPIC_API_KEY``     – API key sent as ``x-api-key``.
* ``AUTONOVEL_WRITER_MODEL`` / ``AUTONOVEL_JUDGE_MODEL`` / ``AUTONOVEL_REVIEW_MODEL``
  – per-role model overrides.

Provider presets hold the regional base URLs and the current model ids so the
pipeline can target MiniMax without hardcoding endpoints or model names in the
individual scripts.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

# -- Provider presets -------------------------------------------------------

# Regional Anthropic-compatible base URLs per provider.
PROVIDER_ENDPOINTS: dict[str, dict[str, str]] = {
    "anthropic": {
        "global_en": "https://api.anthropic.com",
        "cn_zh": "https://api.anthropic.com",
    },
    "minimax": {
        "global_en": "https://api.minimax.io/anthropic",
        "cn_zh": "https://api.minimaxi.com/anthropic",
    },
}

# Default model id per provider and role.  ``writer`` is the primary text model.
PROVIDER_MODELS: dict[str, dict[str, str]] = {
    "anthropic": {
        "writer": "claude-sonnet-4-6",
        "judge": "claude-sonnet-4-6",
        "review": "claude-opus-4-6",
    },
    "minimax": {
        "writer": "MiniMax-M3.1-Flash",
        "judge": "MiniMax-M3.1-Flash",
        "review": "MiniMax-M3.1-Flash",
    },
}

# All current model ids supported by each provider (presets/listing).
PROVIDER_MODEL_IDS: dict[str, list[str]] = {
    "anthropic": ["claude-sonnet-4-6", "claude-opus-4-6"],
    "minimax": ["MiniMax-M3.1-Flash", "MiniMax-M3"],
}

_ROLE_ENV: dict[str, str] = {
    "writer": "AUTONOVEL_WRITER_MODEL",
    "judge": "AUTONOVEL_JUDGE_MODEL",
    "review": "AUTONOVEL_REVIEW_MODEL",
}


@dataclass(frozen=True)
class LLMConfig:
    """Resolved LLM endpoint, credentials and model for a single role."""

    provider: str
    region: str
    api_base: str
    api_key: str
    model: str

    def response_text(self, response: dict) -> str:
        """Extract prose without assuming text precedes thinking blocks.

        The pipeline consumes single-turn prose, not conversation history.
        Keep the response intact so callers can retain all blocks if needed.
        """
        blocks = [block["text"] for block in response["content"]
                  if block.get("type") == "text"]
        if not blocks:
            raise ValueError(
                "The model returned no text blocks; check stop_reason and max_tokens"
            )
        return "".join(blocks)


def _normalize_provider(value: str) -> str:
    provider = (value or "anthropic").strip().lower()
    return provider if provider in PROVIDER_ENDPOINTS else "anthropic"


def _normalize_region(provider: str, value: str) -> str:
    region = (value or "global_en").strip().lower()
    return region if region in PROVIDER_ENDPOINTS[provider] else "global_en"


def resolve(role: str = "writer", *, default: str | None = None,
            api_key: str | None = None) -> LLMConfig:
    """Resolve the LLM endpoint, credentials and model for ``role``.

    ``role`` is one of ``writer``, ``judge`` or ``review``.  Explicit
    environment-variable overrides always take precedence over the provider
    presets, so existing ``.env`` files keep working unchanged.  When the
    MiniMax provider is selected without explicit model overrides, the MiniMax
    preset model for the role is used; otherwise ``default`` (the caller's
    existing Anthropic default) is honored.
    """
    provider = _normalize_provider(os.environ.get("AUTONOVEL_PROVIDER", "anthropic"))
    region = _normalize_region(provider, os.environ.get("AUTONOVEL_REGION", "global_en"))

    api_base = os.environ.get("AUTONOVEL_API_BASE_URL", "").strip()
    if not api_base:
        api_base = PROVIDER_ENDPOINTS[provider][region]

    key = api_key if api_key is not None else os.environ.get("ANTHROPIC_API_KEY", "")

    env_var = _ROLE_ENV.get(role, "AUTONOVEL_WRITER_MODEL")
    env_model = os.environ.get(env_var, "").strip()
    if env_model:
        model = env_model
    elif provider == "minimax":
        model = PROVIDER_MODELS[provider][role]
    elif default is not None:
        model = default
    else:
        model = PROVIDER_MODELS[provider][role]

    return LLMConfig(
        provider=provider,
        region=region,
        api_base=api_base,
        api_key=key,
        model=model,
    )


def messages_url(api_base: str) -> str:
    """Return the Anthropic Messages endpoint for ``api_base``."""
    return f"{api_base.rstrip('/')}/v1/messages"


def auth_headers(api_key: str) -> dict[str, str]:
    """Return the Anthropic Messages API request headers."""
    return {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
