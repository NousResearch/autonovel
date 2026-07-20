#!/usr/bin/env python3
"""
api_client.py — Universal LLM adapter for autonovel.

Provides call_model() that abstracts away provider-specific API formats.
Supports DeepSeek, Anthropic, and OpenAI-compatible endpoints.

Environment:
    AUTONOVEL_PROVIDER    — "deepseek" (default), "anthropic", "openai"
    DEEPSEEK_API_KEY      — Required for deepseek
    ANTHROPIC_API_KEY     — Required for anthropic
    OPENAI_API_KEY        — Required for openai
    AUTONOVEL_WRITER_MODEL  — Model for drafting
    AUTONOVEL_JUDGE_MODEL   — Model for evaluation
    AUTONOVEL_REVIEW_MODEL  — Model for deep review
"""

import os, sys, json
import httpx

DEFAULT_MODELS = {
    "deepseek": {"writer": "deepseek-chat", "judge": "deepseek-chat", "review": "deepseek-reasoner"},
    "anthropic": {"writer": "claude-sonnet-4-6", "judge": "claude-sonnet-4-6", "review": "claude-opus-4-6"},
    "openai": {"writer": "gpt-4o", "judge": "gpt-4o", "review": "o3"},
}

PROVIDER_CONFIGS = {
    "deepseek": {
        "base_url": "https://api.deepseek.com",
        "api_key_var": "DEEPSEEK_API_KEY",
        "auth_scheme": "bearer",
        "chat_endpoint": "/v1/chat/completions",
    },
    "anthropic": {
        "base_url": "https://api.anthropic.com",
        "api_key_var": "ANTHROPIC_API_KEY",
        "auth_scheme": "x-api-key",
        "chat_endpoint": "/v1/messages",
    },
    "openai": {
        "base_url": "https://api.openai.com",
        "api_key_var": "OPENAI_API_KEY",
        "auth_scheme": "bearer",
        "chat_endpoint": "/v1/chat/completions",
    },
}

SYSTEM_PROMPTS = {
    "writer": (
        "You are a literary fiction writer drafting a novel. "
        "You write in third-person limited past tense, locked to one POV character. "
        "You follow the voice definition exactly. You hit every beat in the outline. "
        "You never use words from the banned list. You show, never tell emotions. "
        "Your prose is specific, sensory, grounded. You write the FULL chapter. "
        "You ALWAYS write in FRENCH. The novel is in French. Write the full chapter in French."
    ),
    "judge": (
        "You are an expert literary critic evaluating a chapter of fiction. "
        "Score each dimension 1-10. Be harsh but fair. Identify specific problems. "
        "Return your evaluation as JSON with fields: scores, problems, strengths."
    ),
    "review": (
        "Read the below novel. Review it first as a literary critic and then "
        "as a professor of fiction. Give specific, actionable suggestions."
    ),
}


def call_model(prompt, role="writer", max_tokens=16000, temperature=0.8, system=None):
    provider = os.getenv("AUTONOVEL_PROVIDER", "deepseek").lower().strip()
    if provider not in PROVIDER_CONFIGS:
        provider = "deepseek"
    config = PROVIDER_CONFIGS[provider]

    model = os.getenv(f"AUTONOVEL_{role.upper()}_MODEL", DEFAULT_MODELS.get(provider, DEFAULT_MODELS["deepseek"]).get(role, "deepseek-chat"))

    api_key = os.getenv(config["api_key_var"], "")
    if not api_key:
        print(f"ERROR: {config['api_key_var']} not set in .env", file=sys.stderr)
        sys.exit(1)

    if system is None:
        system = SYSTEM_PROMPTS.get(role, SYSTEM_PROMPTS["writer"])

    is_reasoner = "reasoner" in model.lower()
    headers = {"content-type": "application/json"}

    if provider == "anthropic":
        headers["x-api-key"] = api_key
        headers["anthropic-version"] = "2023-06-01"
        headers["anthropic-beta"] = "context-1m-2025-08-07"
        payload = {"model": model, "max_tokens": max_tokens, "temperature": temperature,
                   "system": system, "messages": [{"role": "user", "content": prompt}]}
        url = f"{config['base_url']}/v1/messages"
    else:
        headers["authorization"] = f"Bearer {api_key}"
        messages = []
        if system and not is_reasoner:
            messages.append({"role": "system", "content": system})
        elif system and is_reasoner:
            prompt = f"{system}\n\n---\n\n{prompt}"
        messages.append({"role": "user", "content": prompt})
        payload = {"model": model, "max_tokens": max_tokens, "messages": messages}
        if not is_reasoner:
            payload["temperature"] = temperature
        url = f"{config['base_url']}{config['chat_endpoint']}"

    try:
        resp = httpx.post(url, headers=headers, json=payload, timeout=max(600, max_tokens // 10))
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        print(f"API error: {e}", file=sys.stderr)
        if hasattr(e, 'response') and hasattr(e.response, 'text'):
            print(e.response.text[:500], file=sys.stderr)
        sys.exit(1)

    if provider == "anthropic":
        return data["content"][0]["text"]
    return data["choices"][0]["message"].get("content", "")


def get_api_key_var():
    provider = os.getenv("AUTONOVEL_PROVIDER", "deepseek").lower().strip()
    config = PROVIDER_CONFIGS.get(provider, PROVIDER_CONFIGS["deepseek"])
    return config["api_key_var"]
