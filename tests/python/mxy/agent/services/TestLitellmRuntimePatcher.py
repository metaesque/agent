"""Unit tests for mxy.agent.services.LitellmRuntimePatcher."""

import asyncio
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import services  # LitellmRuntimePatcher  # noqa: E402


class TestLitellmRuntimePatcher(unittest.TestCase):
    """Verifies cost-map pruning, runner expansion, tool hooks, and import safety."""

    def test_chunkedEncodeQueries(self) -> None:
        """Split embedding queries into <=100-item batches and preserve order."""
        calls: list[list[str]] = []

        class FakeRouter:
            def embedding(self, input: list[str], model: str, **_kw: object) -> dict:
                _ = model
                calls.append(list(input))
                rows = [
                    {"index": i, "embedding": [float(len(tok))]}
                    for i, tok in enumerate(input)
                ]
                return {"data": list(reversed(rows))}

        enc = SimpleNamespace(name="embed-model", litellm_router_instance=FakeRouter())
        res = services.LitellmRuntimePatcher.chunkedEncodeQueries(
            enc, ["a", "bb", "ccc", "dddd", "eeeee"], environ={"LITELLM_EMBED_BATCH_SIZE": "2"}
        )
        self.assertEqual([len(c) for c in calls], [2, 2, 1])
        self.assertEqual(res, [[1.0], [2.0], [3.0], [4.0], [5.0]])

    def test_extractDeclaredTools(self) -> None:
        """Extract declared function names and honor tool_choice=none."""
        cls = services.LitellmRuntimePatcher
        req = {
            "tools": [{"type": "function", "function": {"name": "read_file"}}],
            "optional_params": {"functions": [{"name": "run_tests"}]},
        }
        self.assertEqual(cls.extractDeclaredTools(req), {"read_file", "run_tests"})
        self.assertEqual(
            cls.extractDeclaredTools({**req, "tool_choice": "none"}), set()
        )

    def test_parseToolPayload(self) -> None:
        """Accept fenced JSON for declared tools and reject undeclared names."""
        cls = services.LitellmRuntimePatcher
        fenced = '```json\n{"name": "run_cmd", "parameters": {"cmd": "ls"}}\n```'
        self.assertEqual(
            cls.parseToolPayload(fenced, {"run_cmd"}),
            ("run_cmd", '{"cmd": "ls"}'),
        )
        self.assertIsNone(cls.parseToolPayload(fenced, {"other_tool"}))
        self.assertIsNone(cls.parseToolPayload("plain text", {"run_cmd"}))

    def test_coerceToolCallResponse(self) -> None:
        """Coerce stringified tool JSON only when the request declared that tool."""
        cls = services.LitellmRuntimePatcher
        raw = '{"name": "run_cmd", "arguments": {"cmd": "uptime"}}'
        resp = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="stop",
                    message=SimpleNamespace(content=raw, tool_calls=None),
                )
            ]
        )
        cls.coerceToolCallResponse({}, resp)
        self.assertEqual(resp.choices[0].message.content, raw)
        self.assertIsNone(resp.choices[0].message.tool_calls)

        declared = {"tools": [{"type": "function", "function": {"name": "run_cmd"}}]}
        cls.coerceToolCallResponse(declared, resp)
        self.assertIsNone(resp.choices[0].message.content)
        self.assertEqual(resp.choices[0].finish_reason, "tool_calls")
        self.assertEqual(resp.choices[0].message.tool_calls[0].function.name, "run_cmd")

    def test_buildInterceptorClass(self) -> None:
        """Build async ToolCallInterceptor subclass delegating coercion."""
        interceptor_cls = services.LitellmRuntimePatcher.buildInterceptorClass()
        interceptor = interceptor_cls()
        resp = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="stop",
                    message=SimpleNamespace(
                        content='{"name": "ping", "parameters": {"host": "box"}}',
                        tool_calls=None,
                    ),
                )
            ]
        )
        req = {"tools": [{"type": "function", "function": {"name": "ping"}}]}
        asyncio.run(interceptor.async_post_call_success_hook(req, None, resp))
        self.assertEqual(resp.choices[0].message.tool_calls[0].function.name, "ping")

    def test_expandComputeDeployments_ollama(self) -> None:
        """Fan out multi-node Ollama URLs and strip vLLM chat_template_kwargs."""
        cfg = {
            "model_list": [
                {
                    "model_name": "medium-model",
                    "litellm_params": {
                        "api_base": "os.environ/MEDIUM_MODEL_API_BASE",
                        "num_ctx": 32768,
                        "extra_body": {"chat_template_kwargs": {"thinking": False}},
                    },
                },
                {
                    "model_name": "judge-model",
                    "litellm_params": {
                        "api_base": "http://host.docker.internal:11434",
                    },
                },
            ]
        }
        env = {
            "MESH_BIND_IP": "100.64.0.10",
            "MEDIUM_MODEL_ID": "ollama_chat/qwen3:32b",
            "COMPUTE_RUNNER_URLS": "http://100.64.0.20:11434,http://100.64.0.21:11434",
        }
        expanded = services.LitellmRuntimePatcher.expandComputeDeployments(cfg, env)
        meds = [m for m in expanded["model_list"] if m["model_name"] == "medium-model"]
        self.assertEqual(len(meds), 2)
        self.assertEqual(
            [m["litellm_params"]["api_base"] for m in meds],
            ["http://100.64.0.20:11434", "http://100.64.0.21:11434"],
        )
        self.assertNotIn("extra_body", meds[0]["litellm_params"])
        judge = next(m for m in expanded["model_list"] if m["model_name"] == "judge-model")
        self.assertEqual(judge["litellm_params"]["api_base"], "http://100.64.0.10:11434")

    def test_expandComputeDeployments_vllm(self) -> None:
        """Preserve thinking toggles on vLLM openai/ tiers while dropping num_ctx."""
        cfg = {
            "model_list": [
                {
                    "model_name": "medium-model",
                    "litellm_params": {
                        "api_base": "os.environ/MEDIUM_MODEL_API_BASE",
                        "num_ctx": 65536,
                        "stop": ["assistant\n", "<|eot|>"],
                        "extra_body": {"chat_template_kwargs": {"thinking": False}},
                    },
                },
                {
                    "model_name": "complex-model",
                    "litellm_params": {
                        "api_base": "os.environ/COMPLEX_MODEL_API_BASE",
                        "num_ctx": 131072,
                        "extra_body": {"chat_template_kwargs": {"thinking": True}},
                    },
                },
            ]
        }
        env = {
            "MEDIUM_MODEL_ID": "openai/deepseek-ai/DeepSeek-V4-Flash-0731",
            "COMPLEX_MODEL_ID": "openai/deepseek-ai/DeepSeek-V4-Flash-0731",
            "MEDIUM_RUNNER_URLS": "http://100.64.0.21:8000/v1",
            "COMPLEX_RUNNER_URLS": "http://100.64.0.21:8000/v1",
        }
        expanded = services.LitellmRuntimePatcher.expandComputeDeployments(cfg, env)
        by_name = {m["model_name"]: m["litellm_params"] for m in expanded["model_list"]}
        self.assertNotIn("num_ctx", by_name["medium-model"])
        self.assertNotIn("stop", by_name["medium-model"])
        self.assertFalse(
            by_name["medium-model"]["extra_body"]["chat_template_kwargs"]["thinking"]
        )
        self.assertTrue(
            by_name["complex-model"]["extra_body"]["chat_template_kwargs"]["thinking"]
        )
        self.assertEqual(by_name["complex-model"]["api_base"], "http://100.64.0.21:8000/v1")

    def test_buildLocalTierCostEntries(self) -> None:
        """Emit $0.00 local tiers and dynamic env-configured runner entries."""
        entries = services.LitellmRuntimePatcher.buildLocalTierCostEntries(
            {"MEDIUM_MODEL_ID": "openai/custom/vllm-model"}
        )
        self.assertEqual(entries["simple-model"]["input_cost_per_token"], 0.0)
        self.assertEqual(entries["openai/custom/vllm-model"]["litellm_provider"], "openai")
        self.assertTrue(entries["complex-model"]["supports_reasoning"])

    def test_buildFilteredCostMap(self) -> None:
        """Drop excluded cloud vendors and stay strictly below max_bytes."""
        raw_map = {
            "bedrock/anthropic.claude": {"input_cost_per_token": 1e-5},
            "gemini/gemini-2.5-flash": {"input_cost_per_token": 3e-7, "aliases": ["g"]},
            "deepseek/deepseek-chat": {"input_cost_per_token": 2e-7},
        }
        cmap = services.LitellmRuntimePatcher.buildFilteredCostMap(
            raw_map=raw_map, environ={}, max_bytes=450000
        )
        self.assertNotIn("bedrock/anthropic.claude", cmap)
        self.assertNotIn("aliases", cmap["gemini/gemini-2.5-flash"])
        self.assertIn("deepseek/deepseek-chat", cmap)
        self.assertEqual(cmap["complex-model"]["input_cost_per_token"], 0.0)
        self.assertTrue(len(json.dumps(cmap).encode("utf-8")) < 450000)

    def test_writeFilteredCostMap(self) -> None:
        """Write deterministic JSON cost map under 450 KB to disk."""
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td).resolve() / "state" / "model_cost_map.json"
            written = services.LitellmRuntimePatcher.writeFilteredCostMap(
                dest, environ={}, raw_map={}
            )
            self.assertEqual(written, dest)
            loaded = json.loads(dest.read_text(encoding="utf-8"))
            self.assertEqual(loaded["medium-model"]["input_cost_per_token"], 0.0)

    def test_applyFilteredCostMap(self) -> None:
        """Load state cost map into fake litellm module and invalidate cache."""
        with tempfile.TemporaryDirectory() as td:
            cost_file = Path(td).resolve() / "model_cost_map.json"
            cost_file.write_text(
                json.dumps({"gemini/gemini-3.1-pro-preview": {"input_cost_per_token": 2e-6}}),
                encoding="utf-8",
            )
            fake_mod = SimpleNamespace(model_cost={})
            fake_cls = type("FakeCostMap", (), {})
            invalidated: list[bool] = []
            res = services.LitellmRuntimePatcher.applyFilteredCostMap(
                {"LITELLM_COST_MAP_PATH": str(cost_file)},
                litellm_mod=fake_mod,
                cost_map_cls=fake_cls,
                invalidate_fn=lambda: invalidated.append(True),
            )
            self.assertIn("complex-model", res)
            self.assertIn("gemini/gemini-3.1-pro-preview", fake_mod.model_cost)
            self.assertEqual(fake_cls._backup_model_count, len(res))
            self.assertEqual(invalidated, [True])

    def test_prepareRuntimeArgs(self) -> None:
        """Rewrite --config path when compute runner expansion modifies YAML."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            src_cfg = base / "config.yaml"
            rt_cfg = base / "runtime.yaml"
            src_cfg.write_text(
                yaml.safe_dump(
                    {
                        "model_list": [
                            {
                                "model_name": "medium-model",
                                "litellm_params": {
                                    "api_base": "os.environ/MEDIUM_MODEL_API_BASE"
                                },
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            out_args = services.LitellmRuntimePatcher.prepareRuntimeArgs(
                ["litellm", "--config", str(src_cfg)],
                {
                    "MEDIUM_MODEL_ID": "ollama_chat/qwen3:32b",
                    "COMPUTE_RUNNER_URLS": "http://10.0.0.1:11434,http://10.0.0.2:11434",
                },
                runtime_cfg_path=rt_cfg,
            )
            self.assertEqual(out_args[2], str(rt_cfg))
            rewritten = yaml.safe_load(rt_cfg.read_text(encoding="utf-8"))
            self.assertEqual(len(rewritten["model_list"]), 2)

    def test_installRuntimeHooks(self) -> None:
        """Attach encoder, register models, and append single ToolCallInterceptor."""
        registered: dict = {}
        fake_mod = SimpleNamespace(
            model_cost={},
            callbacks=[],
            register_model=lambda reg: registered.update(reg),
        )
        fake_enc = type("FakeEncoder", (), {})
        res = services.LitellmRuntimePatcher.installRuntimeHooks(
            {"MEDIUM_MODEL_ID": "openai/deepseek-ai/DeepSeek-V4-Flash-0731"},
            litellm_mod=fake_mod,
            encoder_cls=fake_enc,
        )
        self.assertTrue(callable(getattr(fake_enc, "encode_queries", None)))
        self.assertIn("openai/deepseek-ai/DeepSeek-V4-Flash-0731", registered)
        self.assertEqual(len(fake_mod.callbacks), 1)
        self.assertGreater(res["cost_map_count"], 0)

    def test_flow_entrypointImport(self) -> None:
        """Verify importing patch_entrypoint.py executes zero import side effects."""
        ep_path = (
            PROJECT_ROOT
            / "services"
            / "proxies"
            / "litellm"
            / "advanced"
            / "patch_entrypoint.py"
        )
        spec = importlib.util.spec_from_file_location("_litellm_ep_clean", ep_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertFalse(hasattr(mod.LiteLLMRouterEncoder, "encode_queries"))
        self.assertTrue(callable(mod.buildFilteredCostMap))
        self.assertTrue(callable(mod.expandComputeDeployments))
        self.assertTrue(callable(mod.main))


if __name__ == "__main__":
    unittest.main()
