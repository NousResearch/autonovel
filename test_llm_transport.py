"""Offline tests at HTTPX's serialized request boundary.

Run with: uv run --frozen python -m unittest -v test_llm_transport
"""

import ast
import copy
import importlib.util
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import httpx

import llm_config


CALLS = {
    "adversarial_edit": "call_judge",
    "build_arc_summary": "call_writer",
    "build_outline": "call_model",
    "compare_chapters": "call_judge",
    "draft_chapter": "call_writer",
    "evaluate": "call_judge",
    "gen_art": "call_claude",
    "gen_art_directions": "call_claude",
    "gen_audiobook_script": "call_claude",
    "gen_canon": "call_writer",
    "gen_characters": "call_writer",
    "gen_outline": "call_writer",
    "gen_outline_part2": "call_writer",
    "gen_revision": "call_writer",
    "gen_world": "call_writer",
    "reader_panel": "call_reader",
    "review": "call_opus",
    "seed": "call_writer",
}
# These scripts generate a novel at import time. Execute their unchanged setup
# and request function, stopping before manuscript reads and generation.
IMPORT_TIME_GENERATORS = {
    "gen_canon", "gen_characters", "gen_outline", "gen_outline_part2", "gen_world",
}


def load_caller(name):
    path = Path(__file__).with_name(name + ".py")
    with patch("dotenv.load_dotenv"), patch.object(Path, "mkdir"):
        if name in IMPORT_TIME_GENERATORS:
            tree = ast.parse(path.read_text(), filename=str(path))
            index = next(i for i, node in enumerate(tree.body)
                         if isinstance(node, ast.FunctionDef) and node.name == CALLS[name])
            tree.body = tree.body[:index + 1]
            namespace = {"__file__": str(path), "__name__": name}
            exec(compile(tree, str(path), "exec"), namespace)
            return namespace[CALLS[name]]
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return getattr(module, CALLS[name])


class TransportTests(unittest.TestCase):
    def exercise(self, name, environment, model, base, content="A chapter prompt"):
        requests = []

        def handle(transport, request):
            requests.append(request)
            return httpx.Response(200, json={"content": [
                {"type": "thinking", "thinking": "Private reasoning", "signature": "fixture"},
                {"type": "text", "text": '{"result":'},
                {"type": "text", "text": '"ok"}'},
            ]})

        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "fixture-key", **environment}, clear=True):
            caller = load_caller(name)
            with patch.object(httpx.HTTPTransport, "handle_request", handle):
                if name == "reader_panel":
                    result = caller("editor", content)
                else:
                    result = caller(content, max_tokens=4096)
        self.assertEqual(result, {"result": "ok"} if name in {"reader_panel", "build_outline"}
                         else '{"result":"ok"}')
        self.assertEqual(len(requests), 1)
        request = requests[0]
        self.assertEqual(request.method, "POST")
        self.assertEqual(str(request.url), base + "/v1/messages")
        self.assertEqual(request.headers["x-api-key"], "fixture-key")
        self.assertEqual(request.headers["anthropic-version"], "2023-06-01")
        payload = json.loads(request.content)
        self.assertEqual(payload["model"], model)
        self.assertEqual(payload["max_tokens"], 4000 if name == "reader_panel" else 4096)
        if name == "reader_panel":
            self.assertIn(content, payload["messages"][0]["content"])
        else:
            self.assertEqual(payload["messages"], [{"role": "user", "content": content}])
        # Flash's server defaults are adaptive thinking and max effort. Do not
        # serialize disabled thinking, none effort, or unsupported service tiers.
        for field in ("thinking", "output_config", "reasoning_effort", "reasoning_split", "service_tier"):
            self.assertNotIn(field, payload)

    def test_minimax_defaults_and_explicit_models_at_transport(self):
        for region, base in llm_config.PROVIDER_ENDPOINTS["minimax"].items():
            for override in (None, "MiniMax-M3", "MiniMax-M2.7", "custom-saved-model"):
                environment = {"AUTONOVEL_PROVIDER": "minimax", "AUTONOVEL_REGION": region}
                if override:
                    environment.update({f"AUTONOVEL_{role}_MODEL": override
                                        for role in ("WRITER", "JUDGE", "REVIEW")})
                if override == "custom-saved-model":
                    environment["AUTONOVEL_API_BASE_URL"] = "https://custom.example/anthropic"
                for name in CALLS:
                    with self.subTest(script=name, region=region, override=override):
                        self.exercise(name, environment, override or "MiniMax-M3.1-Flash",
                                      environment.get("AUTONOVEL_API_BASE_URL", base))

    def test_existing_provider_defaults_at_transport(self):
        for name in CALLS:
            with self.subTest(script=name):
                with patch.dict(os.environ, {}, clear=True):
                    caller = load_caller(name)
                    model = caller.__globals__["_LLM"].model
                self.assertTrue(model.startswith("claude-"))
                self.exercise(name, {}, model, "https://api.anthropic.com")

    def test_structured_input_blocks_are_preserved(self):
        content = [
            {"type": "text", "text": "Describe the scene"},
            {"type": "image", "source": {"type": "url", "url": "https://example.com/image.png"}},
            {"type": "video", "source": {"type": "url", "url": "https://example.com/video.mp4"}},
        ]
        self.exercise("draft_chapter", {"AUTONOVEL_PROVIDER": "minimax"},
                      "MiniMax-M3.1-Flash", "https://api.minimax.io/anthropic", content)

    def test_response_extraction_preserves_blocks_and_rejects_no_text(self):
        config = llm_config.resolve()
        response = {"content": [
            {"type": "thinking", "thinking": "Reasoning", "signature": "fixture"},
            {"type": "text", "text": "Prose"},
            {"type": "tool_use", "id": "tool-1", "name": "lookup", "input": {}},
        ]}
        before = copy.deepcopy(response)
        self.assertEqual(config.response_text(response), "Prose")
        self.assertEqual(response, before)
        self.assertEqual(config.response_text({"content": [{"type": "text", "text": "Plain"}]}), "Plain")
        with self.assertRaisesRegex(ValueError, "no text blocks"):
            config.response_text({"content": [{"type": "thinking", "thinking": "Reasoning"}],
                                  "stop_reason": "max_tokens"})


if __name__ == "__main__":
    unittest.main()
