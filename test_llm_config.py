"""Tests for llm_config provider resolution.

Run with:  python3 test_llm_config.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import llm_config  # noqa: E402


def _set_env(**mapping):
    for key in ("AUTONOVEL_PROVIDER", "AUTONOVEL_REGION", "AUTONOVEL_API_BASE_URL",
               "ANTHROPIC_API_KEY", "AUTONOVEL_WRITER_MODEL", "AUTONOVEL_JUDGE_MODEL",
               "AUTONOVEL_REVIEW_MODEL"):
        os.environ.pop(key, None)
    for key, value in mapping.items():
        if value is None:
            continue
        os.environ[key] = value


def test_default_anthropic():
    _set_env()
    cfg = llm_config.resolve("writer", default="claude-sonnet-4-6")
    assert cfg.provider == "anthropic"
    assert cfg.region == "global_en"
    assert cfg.api_base == "https://api.anthropic.com"
    assert cfg.model == "claude-sonnet-4-6"
    assert cfg.api_key == ""
    print("ok: default anthropic")


def test_minimax_global():
    _set_env(AUTONOVEL_PROVIDER="minimax", ANTHROPIC_API_KEY="key-123")
    cfg = llm_config.resolve("writer", default="claude-sonnet-4-6")
    assert cfg.provider == "minimax"
    assert cfg.region == "global_en"
    assert cfg.api_base == "https://api.minimax.io/anthropic"
    assert cfg.model == "MiniMax-M3.1-Flash"
    assert cfg.api_key == "key-123"
    print("ok: minimax global")


def test_minimax_china():
    _set_env(AUTONOVEL_PROVIDER="minimax", AUTONOVEL_REGION="cn_zh")
    cfg = llm_config.resolve("judge", default="claude-opus-4-6")
    assert cfg.region == "cn_zh"
    assert cfg.api_base == "https://api.minimaxi.com/anthropic"
    assert cfg.model == "MiniMax-M3.1-Flash"
    print("ok: minimax china")


def test_explicit_base_override():
    _set_env(AUTONOVEL_PROVIDER="minimax",
             AUTONOVEL_API_BASE_URL="https://custom.example/anthropic")
    cfg = llm_config.resolve("writer", default="claude-sonnet-4-6")
    assert cfg.api_base == "https://custom.example/anthropic"
    print("ok: explicit base override")


def test_model_env_override():
    _set_env(AUTONOVEL_PROVIDER="minimax",
             AUTONOVEL_WRITER_MODEL="MiniMax-M2.7")
    cfg = llm_config.resolve("writer", default="claude-sonnet-4-6")
    assert cfg.model == "MiniMax-M2.7"
    print("ok: model env override")


def test_anthropic_uses_caller_default():
    _set_env()
    cfg = llm_config.resolve("review", default="claude-opus-4-6")
    assert cfg.model == "claude-opus-4-6"
    print("ok: anthropic caller default")


def test_messages_url_and_headers():
    assert llm_config.messages_url("https://api.minimax.io/anthropic") == \
        "https://api.minimax.io/anthropic/v1/messages"
    assert llm_config.messages_url("https://api.minimax.io/anthropic/") == \
        "https://api.minimax.io/anthropic/v1/messages"
    headers = llm_config.auth_headers("key-123")
    assert headers["x-api-key"] == "key-123"
    assert headers["anthropic-version"] == "2023-06-01"
    assert headers["content-type"] == "application/json"
    print("ok: messages_url and headers")


def test_provider_model_ids():
    assert llm_config.PROVIDER_MODEL_IDS["minimax"] == ["MiniMax-M3.1-Flash", "MiniMax-M3"]
    print("ok: provider model ids")


def main():
    test_default_anthropic()
    test_minimax_global()
    test_minimax_china()
    test_explicit_base_override()
    test_model_env_override()
    test_anthropic_uses_caller_default()
    test_messages_url_and_headers()
    test_provider_model_ids()
    print("\nAll llm_config tests passed.")


if __name__ == "__main__":
    main()
