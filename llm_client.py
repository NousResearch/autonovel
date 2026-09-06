#!/usr/bin/env python3
"""
Shared LLM client for AutoNovel.

Every model call in the pipeline routes through chat() below. The backend is
chosen once, via the AUTONOVEL_PROVIDER environment variable:

  ollama      (default) local Ollama server, POST /api/chat, no key
  openai      OpenAI Chat Completions, POST /v1/chat/completions, OPENAI_API_KEY
  openrouter  OpenRouter (OpenAI-compatible), OPENROUTER_API_KEY
  anthropic   Anthropic Messages API, POST /v1/messages, ANTHROPIC_API_KEY

The chat() signature is identical across providers, so callers never change.

Configuration (environment variables):
  AUTONOVEL_PROVIDER        ollama | openai | openrouter | anthropic
  AUTONOVEL_TIMEOUT_FACTOR  multiplier on every request timeout (default 2)

  # Ollama
  OLLAMA_BASE_URL           default http://localhost:11434
  OLLAMA_MODEL              default model name

  # OpenAI
  OPENAI_API_KEY, OPENAI_BASE_URL (default https://api.openai.com/v1), OPENAI_MODEL

  # OpenRouter
  OPENROUTER_API_KEY, OPENROUTER_BASE_URL (default https://openrouter.ai/api/v1),
  OPENROUTER_MODEL, OPENROUTER_SITE_URL, OPENROUTER_APP_NAME (optional headers)

  # Anthropic
  ANTHROPIC_API_KEY, ANTHROPIC_BASE_URL (default https://api.anthropic.com),
  ANTHROPIC_MODEL, ANTHROPIC_VERSION (default 2023-06-01)
"""
import os

import httpx

PROVIDER = os.environ.get("AUTONOVEL_PROVIDER", "ollama").strip().lower()

# --- Per-provider endpoints ---
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
# Ollama's default context window is small (~4096). The foundation/eval prompts
# are large (all planning docs at once), so set this to your model's context
# (e.g. 32768) to avoid overflow/runner errors. Unset = use the model default.
try:
    OLLAMA_NUM_CTX = int(os.environ["OLLAMA_NUM_CTX"]) if os.environ.get("OLLAMA_NUM_CTX") else None
except ValueError:
    OLLAMA_NUM_CTX = None
OPENAI_BASE_URL = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
OPENROUTER_BASE_URL = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
ANTHROPIC_BASE_URL = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
ANTHROPIC_VERSION = os.environ.get("ANTHROPIC_VERSION", "2023-06-01")

# --- Per-provider default model (used when a caller passes no model) ---
_DEFAULT_MODELS = {
    "ollama": os.environ.get("OLLAMA_MODEL", "llama3.1"),
    "openai": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
    "openrouter": os.environ.get("OPENROUTER_MODEL", "openai/gpt-4o-mini"),
    "anthropic": os.environ.get("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest"),
}
DEFAULT_MODEL = _DEFAULT_MODELS.get(PROVIDER, _DEFAULT_MODELS["ollama"])

# Anthropic requires max_tokens; use this when a caller passes none.
ANTHROPIC_DEFAULT_MAX_TOKENS = 4096


def _timeout_factor():
    """Multiplier applied to every request timeout (default 2x). Local models
    are slow; raise AUTONOVEL_TIMEOUT_FACTOR for slow hardware."""
    try:
        f = float(os.environ.get("AUTONOVEL_TIMEOUT_FACTOR", "2"))
        return f if f > 0 else 2.0
    except (TypeError, ValueError):
        return 2.0


TIMEOUT_FACTOR = _timeout_factor()


def default_model(provider=None):
    """The default model for a provider (the current provider if None)."""
    prov = (provider or PROVIDER).strip().lower()
    return _DEFAULT_MODELS.get(prov, _DEFAULT_MODELS["ollama"])


def _require_key(env_name, provider):
    key = os.environ.get(env_name, "")
    if not key:
        raise RuntimeError(
            f"{env_name} is not set, but the {provider!r} provider requires it."
        )
    return key


def _post_json(url, *, headers=None, json=None, timeout, provider):
    """POST and return parsed JSON, surfacing the server's error body on
    failure. httpx's raise_for_status() discards the body, but providers put
    the actual reason there (e.g. Ollama returns {"error": "..."} with a 500),
    so we include it in the raised message."""
    resp = httpx.post(url, headers=headers, json=json, timeout=timeout)
    if resp.is_error:
        detail = (resp.text or "").strip()
        if len(detail) > 800:
            detail = detail[:800] + " …"
        raise RuntimeError(
            f"{provider} API error: HTTP {resp.status_code} from {url}"
            + (f"\n{detail}" if detail else "")
        )
    return resp.json()


def chat(
    prompt,
    *,
    system=None,
    model=None,
    max_tokens=None,
    temperature=None,
    json_mode=False,
    timeout=600,
    provider=None,
):
    """Send a single-turn chat and return the assistant's response text.

    Args:
        prompt:      User message content (str).
        system:      Optional system prompt (str).
        model:       Model name; falls back to the provider's default model.
        max_tokens:  Output-token cap (mapped to each provider's field).
        temperature: Sampling temperature.
        json_mode:   Ask for JSON output where the provider supports it
                     (OpenAI/OpenRouter response_format, Ollama format=json).
                     Anthropic has no such flag, so this is best-effort there
                     and callers keep their own JSON-parsing safeguards.
        timeout:     Base timeout in seconds; effective = timeout * TIMEOUT_FACTOR.
        provider:    Override the backend for this one call (e.g. run the review
                     step on a hosted model while the rest uses Ollama). Falls
                     back to AUTONOVEL_PROVIDER.
    """
    prov = (provider or PROVIDER).strip().lower()
    model = model or default_model(prov)
    t = timeout * TIMEOUT_FACTOR

    if prov == "ollama":
        return _chat_ollama(prompt, system, model, max_tokens, temperature, json_mode, t)
    if prov == "openai":
        return _chat_openai_compatible(
            "openai", OPENAI_BASE_URL, _require_key("OPENAI_API_KEY", "openai"), {},
            prompt, system, model, max_tokens, temperature, json_mode, t)
    if prov == "openrouter":
        headers = {}
        if os.environ.get("OPENROUTER_SITE_URL"):
            headers["HTTP-Referer"] = os.environ["OPENROUTER_SITE_URL"]
        if os.environ.get("OPENROUTER_APP_NAME"):
            headers["X-Title"] = os.environ["OPENROUTER_APP_NAME"]
        return _chat_openai_compatible(
            "openrouter", OPENROUTER_BASE_URL, _require_key("OPENROUTER_API_KEY", "openrouter"),
            headers, prompt, system, model, max_tokens, temperature, json_mode, t)
    if prov == "anthropic":
        return _chat_anthropic(prompt, system, model, max_tokens, temperature, json_mode, t)

    raise RuntimeError(
        f"Unknown provider {prov!r} (from AUTONOVEL_PROVIDER or a per-role override). "
        f"Use one of: ollama, openai, openrouter, anthropic."
    )


def _chat_ollama(prompt, system, model, max_tokens, temperature, json_mode, timeout):
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    options = {}
    if max_tokens is not None:
        options["num_predict"] = max_tokens
    if temperature is not None:
        options["temperature"] = temperature
    if OLLAMA_NUM_CTX is not None:
        options["num_ctx"] = OLLAMA_NUM_CTX

    payload = {"model": model, "messages": messages, "stream": False}
    if options:
        payload["options"] = options
    if json_mode:
        payload["format"] = "json"

    data = _post_json(f"{OLLAMA_BASE_URL}/api/chat", json=payload,
                      timeout=timeout, provider="ollama")
    return data["message"]["content"]


def _chat_openai_compatible(provider, base_url, api_key, extra_headers,
                            prompt, system, model, max_tokens, temperature,
                            json_mode, timeout):
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = {"model": model, "messages": messages}
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    if temperature is not None:
        payload["temperature"] = temperature
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    headers.update(extra_headers)

    data = _post_json(f"{base_url}/chat/completions", headers=headers,
                      json=payload, timeout=timeout, provider=provider)
    return data["choices"][0]["message"]["content"]


def _chat_anthropic(prompt, system, model, max_tokens, temperature, json_mode, timeout):
    headers = {
        "x-api-key": _require_key("ANTHROPIC_API_KEY", "anthropic"),
        "anthropic-version": ANTHROPIC_VERSION,
        "content-type": "application/json",
    }
    payload = {
        "model": model,
        "max_tokens": max_tokens if max_tokens is not None else ANTHROPIC_DEFAULT_MAX_TOKENS,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        payload["system"] = system
    if temperature is not None:
        payload["temperature"] = temperature
    # Anthropic has no JSON-mode flag; the caller's prompt asks for JSON and its
    # parse safeguards handle it. json_mode is intentionally a no-op here.

    data = _post_json(f"{ANTHROPIC_BASE_URL}/v1/messages", headers=headers,
                      json=payload, timeout=timeout, provider="anthropic")
    return data["content"][0]["text"]
