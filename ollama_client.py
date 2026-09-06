#!/usr/bin/env python3
"""
Shared Ollama Chat API client for AutoNovel.

Every model call in the pipeline routes through this module. It replaces the
previous direct calls to Anthropic's Messages API (POST /v1/messages) with a
local Ollama server (POST /api/chat).

Configuration (environment variables):
  OLLAMA_BASE_URL   Base URL of the Ollama server. Default http://localhost:11434
  OLLAMA_MODEL      Default model name used when a caller does not pass one.

No API key is required -- Ollama runs locally.
"""
import os

import httpx

# Base URL of the local Ollama server.
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")

# Default model, overridable per call and via the OLLAMA_MODEL env var.
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.1")


def _timeout_factor():
    """Multiplier applied to every request timeout.

    Local models are much slower than a hosted API, so timeouts default to 2x
    the value each caller passes. Raise AUTONOVEL_TIMEOUT_FACTOR for slow
    hardware (e.g. 4 for CPU-only), or lower it for fast setups.
    """
    try:
        f = float(os.environ.get("AUTONOVEL_TIMEOUT_FACTOR", "2"))
        return f if f > 0 else 2.0
    except (TypeError, ValueError):
        return 2.0


TIMEOUT_FACTOR = _timeout_factor()


def chat(
    prompt,
    *,
    system=None,
    model=None,
    max_tokens=None,
    temperature=None,
    json_mode=False,
    timeout=600,
):
    """Send a single-turn chat to the local Ollama server.

    Args:
        prompt:      User message content (str).
        system:      Optional system prompt (str).
        model:       Ollama model name; falls back to OLLAMA_MODEL / DEFAULT_MODEL.
        max_tokens:  Output-token cap. Mapped to Ollama's ``options.num_predict``.
        temperature: Sampling temperature. Mapped to ``options.temperature``.
        json_mode:   If True, ask Ollama to constrain output to valid JSON
                     (``format: "json"``). Callers keep their own JSON-parsing
                     safeguards on top of this.
        timeout:     Base request timeout in seconds; the effective timeout is
                     this times AUTONOVEL_TIMEOUT_FACTOR (default 2).

    Returns:
        The assistant response text (str).
    """
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    options = {}
    if max_tokens is not None:
        options["num_predict"] = max_tokens
    if temperature is not None:
        options["temperature"] = temperature

    payload = {
        "model": model or DEFAULT_MODEL,
        "messages": messages,
        "stream": False,
    }
    if options:
        payload["options"] = options
    if json_mode:
        payload["format"] = "json"

    resp = httpx.post(
        f"{OLLAMA_BASE_URL}/api/chat",
        json=payload,
        timeout=timeout * TIMEOUT_FACTOR,
    )
    resp.raise_for_status()
    return resp.json()["message"]["content"]
