"""Unit tests for mxy.agent.services.HarnessService."""

import ast
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from typing import Any, Dict, Mapping

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import core  # SecretStore  # noqa: E402
from mxy.agent import services  # HarnessService  # noqa: E402


class _FakeRunner:
    """Offline HarnessRunner double for HarnessService delegation tests."""

    def __init__(self) -> None:
        self.last_request: Dict[str, Any] = {}

    def listProviders(self) -> list[Dict[str, Any]]:
        return [
            {
                "id": "agy",
                "ready": True,
                "available_transports": ["acp", "print"],
                "binary_path": "/opt/homebrew/bin/agy",
                "reason": "Installed",
            },
            {
                "id": "local_farm",
                "ready": True,
                "available_transports": ["openai_http"],
                "endpoint": "http://100.64.0.10:4000/v1",
                "reason": "OpenAI HTTP fallback ready",
            },
        ]

    def doctor(self) -> Dict[str, Any]:
        provs = self.listProviders()
        return {
            "ok": True,
            "ready_count": 2,
            "total_count": 2,
            "ready_providers": ["agy", "local_farm"],
            "providers": provs,
            "farm": {"endpoint": "http://100.64.0.10:4000/v1", "has_api_key": True},
        }

    def runTask(self, request: Mapping[str, Any]) -> Dict[str, Any]:
        self.last_request = dict(request)
        return {
            "ok": True,
            "provider": str(request.get("provider") or "agy"),
            "transport": str(request.get("transport") or "print"),
            "output": "task-ok",
            "exit_code": 0,
        }


class TestHarnessService(unittest.TestCase):
    """Verify state dotenv resolution, 0600 secrets, table width, and delegation."""

    @staticmethod
    def _scaffold(base: Path) -> tuple[Path, Path, Path]:
        """Build synthetic nested agent_root, state/agent, and 0600 secrets dir."""
        parent = base / "mc_umbrella"
        agent_root = parent / "workspace" / "src" / "projects" / "agent"
        (agent_root / "services" / "proxies" / "litellm").mkdir(parents=True)
        (agent_root.parent / "core" / "lib" / "python").mkdir(parents=True)
        state_dir = parent / "state" / "agent"
        (state_dir / "services" / "proxies" / "litellm").mkdir(parents=True)
        sec_dir = base / "home" / ".config" / "mxy" / "agent"
        return agent_root, state_dir, sec_dir

    def test_resolveFarmConfig_state(self) -> None:
        """Resolve MESH_BIND_IP:4000/v1 and ACTIVE_PROXY_KEY without leaking key."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, state_dir, sec_dir = self._scaffold(Path(td).resolve())
            (state_dir / ".env.cluster").write_text(
                "MESH_BIND_IP=100.101.10.5\n", encoding="utf-8"
            )
            store = core.SecretStore(
                agent_root=agent_root, secrets_dir=sec_dir, environ={}
            )
            store.saveScope(
                agent_root / "services" / "proxies" / "litellm",
                {"ACTIVE_PROXY_KEY": "sk-secret-999"},
            )
            svc = services.HarnessService(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={},
                sdk_loader=lambda: None,
                which_fn=lambda name: "/opt/homebrew/bin/agy" if name == "agy" else None,
            )
            cfg = svc.resolveFarmConfig()
            self.assertEqual(cfg["endpoint"], "http://100.101.10.5:4000/v1")
            self.assertEqual(cfg["endpoint_source"], "state:MESH_BIND_IP")
            self.assertTrue(cfg["has_api_key"])
            self.assertFalse("sk-secret-999" in json.dumps(cfg))

            doc = svc.doctor()
            self.assertTrue(doc["ok"])
            self.assertTrue("local_farm" in doc["ready_providers"])
            self.assertFalse("sk-secret-999" in json.dumps(doc))

    def test_resolveFarmConfig_proxy(self) -> None:
        """Prefer ACTIVE_PROXY_HOST over local MESH_BIND_IP on non-proxy nodes."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, state_dir, sec_dir = self._scaffold(Path(td).resolve())
            (state_dir / ".env.cluster").write_text(
                "ACTIVE_PROXY_HOST=100.123.133.121\nMESH_BIND_IP=100.101.218.106\n",
                encoding="utf-8",
            )
            svc = services.HarnessService(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={},
                sdk_loader=lambda: object(),
            )
            cfg = svc.resolveFarmConfig()
            self.assertEqual(cfg["endpoint"], "http://100.123.133.121:4000/v1")
            self.assertEqual(cfg["endpoint_source"], "state:ACTIVE_PROXY_HOST")
            text = svc.formatDoctorText(svc.doctor(), max_width=80)
            self.assertTrue("farm_backend  : urllib_openai_http" in text)

    def test_resolveFarmConfig_farmProfile(self) -> None:
        """Fall back to farm_profile.json and farm SecretStore under Tier-0 profile."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, state_dir, sec_dir = self._scaffold(Path(td).resolve())
            (state_dir / "profile.json").write_text(
                json.dumps(
                    {
                        "tier": 0,
                        "nodes": [
                            {
                                "hostname": "peridot",
                                "planes": ["control", "proxy"],
                                "hardware": {"ip_address": "127.0.0.1"},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (state_dir / "farm_profile.json").write_text(
                json.dumps(
                    {
                        "tier": 2,
                        "nodes": [
                            {
                                "hostname": "control",
                                "planes": ["control", "proxy"],
                                "hardware": {"ip_address": "100.123.133.121"},
                            },
                            {
                                "hostname": "spark1",
                                "planes": ["compute"],
                                "hardware": {"ip_address": "100.123.133.122"},
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (state_dir / ".env.cluster").write_text(
                "ACTIVE_PROXY_HOST=127.0.0.1\nMESH_BIND_IP=127.0.0.1\n",
                encoding="utf-8",
            )
            store = core.SecretStore(
                agent_root=agent_root, secrets_dir=sec_dir, environ={}
            )
            store.saveScope(
                agent_root / "services" / "proxies" / "litellm",
                {"ACTIVE_PROXY_KEY": "sk-local-tier0-only"},
            )
            store.ensureDir()
            (store.secrets_dir / "farm.json").write_text(
                json.dumps({"ACTIVE_PROXY_KEY": "sk-farm-tier2-secret"}),
                encoding="utf-8",
            )
            svc = services.HarnessService(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={},
                sdk_loader=lambda: None,
            )
            cfg = svc.resolveFarmConfig()
            self.assertEqual(cfg["endpoint"], "http://100.123.133.121:4000/v1")
            self.assertEqual(cfg["endpoint_source"], "state:farm_profile.json")
            self.assertTrue(cfg["has_api_key"])
            self.assertFalse("sk-farm-tier2-secret" in json.dumps(cfg))
            self.assertFalse("sk-local-tier0-only" in json.dumps(cfg))
            _ep, resolved_key, _src = svc._resolveCredentials()
            self.assertEqual(resolved_key, "sk-farm-tier2-secret")
            doc = svc.doctor()
            self.assertTrue("local_farm" in doc["ready_providers"])

    def test_resolveFarmConfig_farmScope(self) -> None:
        """Resolve LITELLM_PROXY_URL and key from farm SecretStore on local profile."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, state_dir, sec_dir = self._scaffold(Path(td).resolve())
            (state_dir / "profile.json").write_text(
                json.dumps(
                    {
                        "nodes": [
                            {
                                "hostname": "peridot",
                                "planes": ["control"],
                                "hardware": {"ip_address": "100.101.218.106"},
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (state_dir / ".env.cluster").write_text(
                "MESH_BIND_IP=100.101.218.106\n", encoding="utf-8"
            )
            store = core.SecretStore(
                agent_root=agent_root, secrets_dir=sec_dir, environ={}
            )
            store.ensureDir()
            (store.secrets_dir / "farm.json").write_text(
                json.dumps(
                    {
                        "LITELLM_PROXY_URL": "http://100.123.133.121:4000/v1",
                        "LITELLM_MASTER_KEY": "sk-farm-master-88",
                    }
                ),
                encoding="utf-8",
            )
            svc = services.HarnessService(
                agent_root=agent_root, secrets_dir=sec_dir, environ={}
            )
            cfg = svc.resolveFarmConfig()
            self.assertEqual(cfg["endpoint"], "http://100.123.133.121:4000/v1")
            self.assertEqual(cfg["endpoint_source"], "secret:farm:LITELLM_PROXY_URL")
            self.assertTrue(cfg["has_api_key"])
            self.assertFalse("sk-farm-master-88" in json.dumps(cfg))

    def test_resolveFarmConfig_envOverride(self) -> None:
        """Keep explicit env and constructor endpoints above farm_profile fallback."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, state_dir, sec_dir = self._scaffold(Path(td).resolve())
            (state_dir / "profile.json").write_text(
                json.dumps({"tier": 0, "nodes": [{"hostname": "peridot"}]}),
                encoding="utf-8",
            )
            (state_dir / "farm_profile.json").write_text(
                json.dumps(
                    {
                        "nodes": [
                            {
                                "hostname": "control",
                                "planes": ["control"],
                                "hardware": {"ip_address": "100.123.133.121"},
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            env_svc = services.HarnessService(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={"LITELLM_PROXY_URL": "http://10.0.0.5:4000/v1"},
            )
            self.assertEqual(
                env_svc.resolveFarmConfig()["endpoint"], "http://10.0.0.5:4000/v1"
            )
            self.assertEqual(
                env_svc.resolveFarmConfig()["endpoint_source"],
                "env:LITELLM_PROXY_URL",
            )
            exp_svc = services.HarnessService(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={"LITELLM_PROXY_URL": "http://10.0.0.5:4000/v1"},
                endpoint="http://10.0.0.9:4000/v1",
            )
            self.assertEqual(
                exp_svc.resolveFarmConfig()["endpoint"], "http://10.0.0.9:4000/v1"
            )
            self.assertEqual(
                exp_svc.resolveFarmConfig()["endpoint_source"], "explicit"
            )

    def test_resolveFarmConfig_loopback(self) -> None:
        """Fall back to farm_profile.json when dotenvs resolve to loopback only."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, state_dir, sec_dir = self._scaffold(Path(td).resolve())
            (state_dir / ".env.cluster").write_text(
                "ACTIVE_PROXY_HOST=127.0.0.1\n", encoding="utf-8"
            )
            (state_dir / "farm_profile.json").write_text(
                json.dumps(
                    {
                        "nodes": [
                            {
                                "hostname": "control",
                                "planes": ["control"],
                                "hardware": {"ip_address": "100.123.133.121"},
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            svc = services.HarnessService(
                agent_root=agent_root, secrets_dir=sec_dir, environ={}
            )
            cfg = svc.resolveFarmConfig()
            self.assertEqual(cfg["endpoint"], "http://100.123.133.121:4000/v1")
            self.assertEqual(cfg["endpoint_source"], "state:farm_profile.json")

    def test_formatProvidersTable_width(self) -> None:
        """Keep rendered TextTable lines strictly within 80 columns."""
        rows = [
            {
                "id": "local_farm",
                "ready": True,
                "available_transports": ["openai_http"],
                "endpoint": "http://100.101.10.5:4000/v1/very/long/endpoint/path/for/clamping",
            },
            {
                "id": "claude",
                "ready": False,
                "available_transports": [],
                "reason": "Binary not on PATH (claude)",
            },
        ]
        rendered = services.HarnessService.formatProvidersTable(rows, max_width=80)
        lines = rendered.splitlines()
        self.assertGreaterEqual(len(lines), 4)
        for line in lines:
            self.assertLessEqual(len(line), 80, line)

    def test_formatDoctorText(self) -> None:
        """Render doctor header and provider table with secret-free key status."""
        fake = _FakeRunner()
        with tempfile.TemporaryDirectory() as td:
            agent_root, _state, sec_dir = self._scaffold(Path(td).resolve())
            svc = services.HarnessService(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={},
                runner=fake,
            )
            text = svc.formatDoctorText(svc.doctor(), max_width=80)
            self.assertTrue("[OK] Meta(Agent) Harness Doctor" in text)
            self.assertTrue("farm_api_key" in text)

    def test_runTask_delegate(self) -> None:
        """Forward normalized execution requests to the bound HarnessRunner."""
        fake = _FakeRunner()
        with tempfile.TemporaryDirectory() as td:
            agent_root, _state, sec_dir = self._scaffold(Path(td).resolve())
            svc = services.HarnessService(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={},
                runner=fake,
            )
            res = svc.runTask({"provider": "agy", "transport": "print", "prompt": "Hi"})
            self.assertTrue(res["ok"])
            self.assertEqual(res["output"], "task-ok")
            self.assertEqual(fake.last_request["prompt"], "Hi")

    def test_resolveTaskRequest_files(self) -> None:
        """Load JSON spec_file and relative prompt_file without long CLI lines."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, _state, sec_dir = self._scaffold(Path(td).resolve())
            work_dir = agent_root.parent / "config" / "work"
            work_dir.mkdir(parents=True)
            (work_dir / "task_prompt.txt").write_text(
                "Implement GcalSyncer diffing.\n", encoding="utf-8"
            )
            (work_dir / "task_spec.json").write_text(
                json.dumps(
                    {
                        "provider": "agy",
                        "transport": "print",
                        "mode": "auto",
                        "timeout_sec": 600.0,
                        "prompt_file": "task_prompt.txt",
                        "add_dirs": ["tasks"],
                        "verify": True,
                    }
                ),
                encoding="utf-8",
            )
            svc = services.HarnessService(
                agent_root=agent_root, secrets_dir=sec_dir, environ={}
            )
            req = svc.resolveTaskRequest({"spec_file": "config/work/task_spec.json"})
            self.assertEqual(req["provider"], "agy")
            self.assertEqual(req["transport"], "print")
            self.assertEqual(req["timeout_sec"], 600.0)
            self.assertTrue(req["verify"])
            self.assertEqual(req["prompt"].strip(), "Implement GcalSyncer diffing.")

    def test_resolveTaskRequest_override(self) -> None:
        """Allow CLI flags and stdin prompt_file to override spec_file defaults."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, _state, sec_dir = self._scaffold(Path(td).resolve())
            spec_p = agent_root.parent / "spec.json"
            spec_p.write_text(
                json.dumps({"provider": "agy", "model": "gemini-4-neon-medium"}),
                encoding="utf-8",
            )
            svc = services.HarnessService(
                agent_root=agent_root, secrets_dir=sec_dir, environ={}
            )
            req = svc.resolveTaskRequest(
                {
                    "spec_file": str(spec_p),
                    "provider": "gemini",
                    "prompt_file": "-",
                    "add_dirs": ["hcip/data/tasks"],
                },
                stdin_text="Prompt from stdin",
            )
            self.assertEqual(req["provider"], "gemini")
            self.assertEqual(req["model"], "gemini-4-neon-medium")
            self.assertEqual(req["prompt"], "Prompt from stdin")
            self.assertEqual(req["add_dirs"], ["hcip/data/tasks"])

    def test_resolveTaskRequest_stream(self) -> None:
        """Honor explicit stream boolean override on resolved task requests."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, _state, sec_dir = self._scaffold(Path(td).resolve())
            svc = services.HarnessService(
                agent_root=agent_root, secrets_dir=sec_dir, environ={}
            )
            req_on = svc.resolveTaskRequest({"prompt": "Ping", "stream": True})
            self.assertTrue(req_on["stream"])
            req_off = svc.resolveTaskRequest({"prompt": "Ping", "stream": False})
            self.assertFalse(req_off["stream"])

    def test_resolveTaskRequest_nocwd(self) -> None:
        """Anchor relative spec and prompt paths without consulting Path.cwd()."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, _state, sec_dir = self._scaffold(base)
            cwd_dir = base / "stray_cwd"
            cwd_dir.mkdir(parents=True)
            (cwd_dir / "decoy_spec.json").write_text(
                json.dumps({"provider": "agy", "prompt": "from-cwd"}),
                encoding="utf-8",
            )
            (cwd_dir / "decoy_prompt.txt").write_text("from-cwd", encoding="utf-8")
            (cwd_dir / "shared.txt").write_text("wrong-cwd-copy", encoding="utf-8")
            (agent_root.parent / "shared.txt").write_text(
                "right-projects-root-copy", encoding="utf-8"
            )
            svc = services.HarnessService(
                agent_root=agent_root, secrets_dir=sec_dir, environ={}
            )
            prev_cwd = os.getcwd()
            try:
                os.chdir(cwd_dir)
                with self.assertRaises(ValueError):
                    svc.resolveTaskRequest({"spec_file": "decoy_spec.json"})
                with self.assertRaises(ValueError):
                    svc.resolveTaskRequest({"prompt_file": "decoy_prompt.txt"})
                req = svc.resolveTaskRequest({"prompt_file": "shared.txt"})
                self.assertEqual(req["prompt"], "right-projects-root-copy")
            finally:
                os.chdir(prev_cwd)

    def test_flow_docstring(self) -> None:
        """Confirm HarnessService module contains exactly one top docstring."""
        src_path = (
            PROJECT_ROOT
            / "lib"
            / "python"
            / "mxy"
            / "agent"
            / "services"
            / "HarnessService.py"
        )
        tree = ast.parse(src_path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(tree.body), 2)
        self.assertIsInstance(tree.body[0], ast.Expr)
        self.assertNotIsInstance(tree.body[1], ast.Expr)


if __name__ == "__main__":
    unittest.main()
