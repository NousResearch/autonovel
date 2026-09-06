#!/usr/bin/env python3
"""
Backwards-compatibility shim.

The client is now provider-agnostic and lives in llm_client.py (Ollama,
OpenAI, OpenRouter, or Anthropic, selected by AUTONOVEL_PROVIDER). This module
re-exports the same names so any old `from ollama_client import chat` keeps
working. Prefer importing from llm_client in new code.
"""
from llm_client import (  # noqa: F401
    chat,
    DEFAULT_MODEL,
    TIMEOUT_FACTOR,
    PROVIDER,
    OLLAMA_BASE_URL,
)
