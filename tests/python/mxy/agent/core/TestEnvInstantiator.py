"""Unit tests for mxy.agent.core.EnvInstantiator template rendering."""

"""Unit tests for mxy.agent.core.EnvInstantiator template rendering."""

import importlib.util
import io
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import core  # EnvInstantiator, SecretStore  # noqa: E402


class TestEnvInstantiator(unittest.TestCase):
    """Verifies AUTO_PWD parent anchoring, 0600 secrets, prompts, and teardown."""

    @staticmethod
    def _scaffoldFixture(base: Path) -> tuple[Path, Path, core.SecretStore]:
        """Create nested workspace/src/projects/agent fixture and SecretStore."""
        parent = base / "mc_parent"
        (parent / "config").mkdir(parents=True)
        (parent / "workspace").mkdir(parents=True)
        agent_root = parent / "workspace" / "src" / "projects" / "agent"
        (agent_root / "bin").mkdir(parents=True)
        (agent_root / "services" / "proxies" / "litellm").mkdir(parents=True)
        (agent_root.parent / "core" / "lib" / "python").mkdir(parents=True)
        (agent_root.parent / "config").mkdir(parents=True)
        store = core.SecretStore(
            agent_root=agent_root,
            secrets_dir=base / "home" / ".config" / "mxy" / "agent",
            environ={},
        )
        return parent, agent_root, store

    def test_generatePassword(self) -> None:
        """Mint cryptographic tokens with expected length and sk- prefix."""
        tok = core.EnvInstantiator.generatePassword(length=20, prefix="sk-")
        self.assertTrue(tok.startswith("sk-"))
        self.assertEqual(len(tok), 23)

    def test_resolveEnvPath(self) -> None:
        """Map root and provider dotenv outputs into METACLAW_PARENT/state/agent."""
        with tempfile.TemporaryDirectory() as td:
            parent, agent_root, store = self._scaffoldFixture(Path(td).resolve())
            prov = agent_root / "services" / "proxies" / "litellm"
            inst = core.EnvInstantiator(
                agent_root=agent_root, secret_store=store, environ={}
            )
            self.assertEqual(
                inst.resolveEnvPath(agent_root),
                parent / "state" / "agent" / ".env",
            )
            self.assertEqual(
                inst.resolveEnvPath(prov),
                parent
                / "state"
                / "agent"
                / "services"
                / "proxies"
                / "litellm"
                / ".env",
            )

    def test_instantiateDir_defaults(self) -> None:
        """Render root .env into state/agent and purge stale in-tree .env."""
        with tempfile.TemporaryDirectory() as td:
            parent, agent_root, store = self._scaffoldFixture(Path(td).resolve())
            (agent_root / ".env").write_text("STALE=1\n", encoding="utf-8")
            (agent_root / ".env.template").write_text(
                "METACLAW_ROOT=change_me_to_AUTO_PWD\n"
                "METACLAW_WORKSPACE=change_me_to_AUTO_PWD[../workspace]\n"
                "METACLAW_CONFIG=change_me_to_AUTO_PWD[../config]\n"
                "EXTERNAL_DRIVE_PATH=change_me_to_AUTO_PWD[../external/metaclaw]\n",
                encoding="utf-8",
            )
            inst = core.EnvInstantiator(
                agent_root=agent_root,
                secret_store=store,
                environ={},
                input_fn=lambda _p: "",
                keep_legacy_json=False,
            )
            res = inst.instantiateDir(agent_root, interactive=True)
            self.assertFalse(res["skipped"])
            state_env = parent / "state" / "agent" / ".env"
            self.assertEqual(res["env_path"], str(state_env))
            self.assertFalse((agent_root / ".env").exists())
            body = state_env.read_text(encoding="utf-8")
            self.assertTrue(f"METACLAW_ROOT={agent_root}\n" in body)
            self.assertTrue(f"METACLAW_WORKSPACE={parent / 'workspace'}\n" in body)
            self.assertTrue(f"METACLAW_CONFIG={parent / 'config'}\n" in body)
            self.assertTrue(
                f"EXTERNAL_DRIVE_PATH={parent / 'external' / 'metaclaw'}\n" in body
            )
            mode = stat.S_IMODE(state_env.stat().st_mode)
            self.assertEqual(mode, 0o600)
            self.assertFalse((agent_root / ".env.json").exists())

    def test_instantiateDir_cached(self) -> None:
        """Heal drifted cached workspace/src/config values automatically."""
        with tempfile.TemporaryDirectory() as td:
            parent, agent_root, store = self._scaffoldFixture(Path(td).resolve())
            drifted = parent / "workspace" / "src" / "config"
            store.saveScope(agent_root, {"METACLAW_CONFIG": str(drifted)})
            (agent_root / ".env.template").write_text(
                "METACLAW_CONFIG=change_me_to_AUTO_PWD[../config]\n",
                encoding="utf-8",
            )
            inst = core.EnvInstantiator(
                agent_root=agent_root,
                secret_store=store,
                environ={},
                input_fn=lambda _p: "",
            )
            inst.instantiateDir(agent_root, interactive=True)
            self.assertEqual(
                store.loadScope(agent_root)["METACLAW_CONFIG"],
                str(parent / "config"),
            )

    def test_instantiateDir_prompt(self) -> None:
        """Capture interactive input and keep empty defaults blank on Enter."""
        with tempfile.TemporaryDirectory() as td:
            parent, agent_root, store = self._scaffoldFixture(Path(td).resolve())
            prov = agent_root / "services" / "proxies" / "litellm"
            (prov / ".env.template").write_text(
                "GEMINI_API_KEY=change_me_to_GEMINI_API_KEY[]\n"
                "SIMPLE_MODEL_API_BASE=change_me_to_ENDPOINT_BASE_URL[]\n"
                "ACTIVE_PROXY_KEY=change_me_to_AUTO_PASSWORD_SK\n",
                encoding="utf-8",
            )
            prompts: list[str] = []
            answers = iter(["test-gem-key", "", ""])

            def _fakeInput(prompt_text: str) -> str:
                prompts.append(prompt_text)
                return next(answers)

            inst = core.EnvInstantiator(
                agent_root=agent_root,
                secret_store=store,
                environ={},
                input_fn=_fakeInput,
                keep_legacy_json=False,
            )
            inst.instantiateDir(prov, interactive=True)
            self.assertFalse("[GEMINI_API_KEY]" in prompts[0])
            self.assertFalse("[ENDPOINT_BASE_URL]" in prompts[1])
            self.assertTrue("(empty default)" in prompts[0])
            self.assertTrue("(empty default; ENDPOINT_BASE_URL)" in prompts[1])
            saved = store.loadScope(prov)
            self.assertEqual(saved["GEMINI_API_KEY"], "test-gem-key")
            self.assertEqual(saved["SIMPLE_MODEL_API_BASE"], "")
            self.assertTrue(str(saved["ACTIVE_PROXY_KEY"]).startswith("sk-"))
            self.assertFalse((prov / ".env").exists())
            self.assertTrue(
                (
                    parent
                    / "state"
                    / "agent"
                    / "services"
                    / "proxies"
                    / "litellm"
                    / ".env"
                ).is_file()
            )

    def test_instantiateDir_seeded(self) -> None:
        """Populate empty KEY= template overrides when seeded in SecretStore."""
        with tempfile.TemporaryDirectory() as td:
            parent, agent_root, store = self._scaffoldFixture(Path(td).resolve())
            ollama = agent_root / "services" / "runners" / "ollama"
            ollama.mkdir(parents=True)
            (ollama / ".env.template").write_text(
                "OLLAMA_PORT=11434\n"
                "OLLAMA_VULKAN=\n"
                "ROCR_VISIBLE_DEVICES=\n",
                encoding="utf-8",
            )
            store.saveScope(
                ollama,
                {
                    "OLLAMA_PORT": "9999",
                    "OLLAMA_VULKAN": "1",
                    "ROCR_VISIBLE_DEVICES": "none",
                },
            )
            inst = core.EnvInstantiator(
                agent_root=agent_root, secret_store=store, environ={}
            )
            inst.instantiateDir(ollama, interactive=False)
            state_env = (
                parent
                / "state"
                / "agent"
                / "services"
                / "runners"
                / "ollama"
                / ".env"
            )
            rendered = state_env.read_text(encoding="utf-8")
            self.assertTrue("OLLAMA_PORT=11434\n" in rendered)
            self.assertTrue("OLLAMA_VULKAN=1\n" in rendered)
            self.assertTrue("ROCR_VISIBLE_DEVICES=none\n" in rendered)

    def test_instantiateDir_teardown(self) -> None:
        """Remove state and legacy .env files while leaving SecretStore intact."""
        with tempfile.TemporaryDirectory() as td:
            parent, agent_root, store = self._scaffoldFixture(Path(td).resolve())
            state_env = parent / "state" / "agent" / ".env"
            state_env.parent.mkdir(parents=True, exist_ok=True)
            state_env.write_text("A=1\n", encoding="utf-8")
            (agent_root / ".env").write_text("LEGACY=1\n", encoding="utf-8")
            store.saveScope(agent_root, {"A": "1"})
            inst = core.EnvInstantiator(
                agent_root=agent_root, secret_store=store, environ={}
            )
            res = inst.instantiateDir(agent_root, teardown=True)
            self.assertTrue(res["removed"])
            self.assertFalse(state_env.exists())
            self.assertFalse((agent_root / ".env").exists())
            self.assertEqual(store.loadScope(agent_root), {"A": "1"})

    def test_instantiateAll(self) -> None:
        """Render root and active symlinked service .env files under state/agent."""
        with tempfile.TemporaryDirectory() as td:
            parent, agent_root, store = self._scaffoldFixture(Path(td).resolve())
            (agent_root / ".env.template").write_text(
                "NETWORK_NAME=openclaw-network\n", encoding="utf-8"
            )
            prov = agent_root / "services" / "proxies" / "litellm"
            (prov / ".env.template").write_text(
                "LITELLM_PORT=4000\n", encoding="utf-8"
            )
            (agent_root / "services" / "proxy").symlink_to(
                Path("proxies") / "litellm"
            )
            inst = core.EnvInstantiator(
                agent_root=agent_root,
                secret_store=store,
                environ={"OPENCLAW_SKIP_ENV": "1"},
            )
            summary = inst.instantiateAll()
            self.assertEqual(summary["count"], 2)
            state_root = parent / "state" / "agent"
            self.assertTrue((state_root / ".env").is_file())
            self.assertTrue(
                (state_root / "services" / "proxies" / "litellm" / ".env").is_file()
            )
            self.assertFalse((agent_root / ".env").exists())
            self.assertFalse((prov / ".env").exists())

    def test_instantiateDir_auto(self) -> None:
        """Mint and persist AUTO_PASSWORD tokens with zero TEARDOWN_DUMMY_VALUE."""
        with tempfile.TemporaryDirectory() as td:
            parent, agent_root, store = self._scaffoldFixture(Path(td).resolve())
            prov = agent_root / "services" / "proxies" / "litellm"
            (prov / ".env.template").write_text(
                "DB_PASS=change_me_to_AUTO_PASSWORD\n"
                "ACTIVE_PROXY_KEY=change_me_to_AUTO_PASSWORD_SK\n"
                "GEMINI_API_KEY=change_me_to_GEMINI_API_KEY[]\n",
                encoding="utf-8",
            )
            store.saveScope(prov, {"GEMINI_API_KEY": "TEARDOWN_DUMMY_VALUE"})
            inst = core.EnvInstantiator(
                agent_root=agent_root, secret_store=store, environ={}
            )
            inst.instantiateDir(prov, interactive=False)
            state_env = (
                parent / "state" / "agent" / "services" / "proxies" / "litellm" / ".env"
            )
            first_body = state_env.read_text(encoding="utf-8")
            self.assertFalse("TEARDOWN_DUMMY_VALUE" in first_body)
            self.assertTrue("GEMINI_API_KEY=\n" in first_body)
            saved = store.loadScope(prov)
            self.assertEqual(len(saved["DB_PASS"]), 24)
            self.assertTrue(str(saved["ACTIVE_PROXY_KEY"]).startswith("sk-"))
            self.assertFalse("GEMINI_API_KEY" in saved)

            inst.instantiateDir(prov, interactive=False)
            self.assertEqual(state_env.read_text(encoding="utf-8"), first_body)

    def test_flow_cli_stdin(self) -> None:
        """Ignore environ PWD and upsert JSON secrets via env_instantiate --set-stdin."""
        cli_path = PROJECT_ROOT / "bin" / "env_instantiate.py"
        spec = importlib.util.spec_from_file_location("_test_env_cli", cli_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as td:
            _, agent_root, store = self._scaffoldFixture(Path(td).resolve())
            prov = agent_root / "services" / "proxies" / "litellm"
            self.assertEqual(
                mod._inferTargetDir(agent_root, None, {"PWD": str(prov)}),
                agent_root,
            )
            self.assertEqual(
                mod._inferTargetDir(agent_root, "./services/proxies/litellm"),
                prov,
            )
            payload = io.StringIO(
                json.dumps({"ACTIVE_PROXY_KEY": "sk-stdin-secret", "GEMINI_API_KEY": "g-1"})
            )
            count = mod._applySetStdin(store, prov, payload, delete_legacy=True)
            self.assertEqual(count, 2)
            self.assertEqual(
                store.loadScope(prov),
                {"ACTIVE_PROXY_KEY": "sk-stdin-secret", "GEMINI_API_KEY": "g-1"},
            )

    def test_flow_remote_ssh(self) -> None:
        """Enforce accept-new SSH and stdin secret piping across cluster CLIs."""
        setup_path = PROJECT_ROOT / "bin" / "cluster_setup.py"
        wiz_path = PROJECT_ROOT / "bin" / "wizard_cluster.py"
        spec_s = importlib.util.spec_from_file_location("_test_cluster_setup", setup_path)
        assert spec_s is not None and spec_s.loader is not None
        setup_mod = importlib.util.module_from_spec(spec_s)
        spec_s.loader.exec_module(setup_mod)

        captured = {}

        def fake_subproc(cmd, **kwargs):
            captured["cmd"] = list(cmd)
            captured["input"] = kwargs.get("input")
            return subprocess.CompletedProcess(list(cmd), 0, "", "")

        with mock.patch.object(setup_mod.subprocess, "run", side_effect=fake_subproc):
            setup_mod.run_remote(
                "100.64.0.2", "wmh", None, "cmd", hide=True, stdin_data='{"K":"V"}'
            )
        self.assertTrue("StrictHostKeyChecking=accept-new" in captured["cmd"])
        self.assertFalse("UserKnownHostsFile=/dev/null" in captured["cmd"])
        self.assertEqual(captured["input"], '{"K":"V"}')

        setup_src = setup_path.read_text(encoding="utf-8")
        wiz_src = wiz_path.read_text(encoding="utf-8")
        for label, src in (("cluster_setup.py", setup_src), ("wizard_cluster.py", wiz_src)):
            self.assertFalse("UserKnownHostsFile=/dev/null" in src, label)
            self.assertFalse("StrictHostKeyChecking=no" in src, label)
            self.assertTrue("StrictHostKeyChecking=accept-new" in src, label)
        self.assertTrue("--set-stdin" in setup_src)
        self.assertFalse("--set {" in setup_src)

    def _assertComposeHardening(self, svc_root: Path) -> None:
        """Verify universal healthchecks and 3-bridge network segmentation."""
        import yaml

        expected_nets = {
            "fetchers/crawl4ai": {"openclaw-exec"},
            "browsers/browseruse": {"openclaw-exec"},
            "gateways/openclaw": {"openclaw-control", "openclaw-exec"},
            "proxies/litellm": {"openclaw-control", "openclaw-exec"},
            "forwarders/fluentbit": {"openclaw-archive"},
            "loggers/victorialogs": {"openclaw-archive"},
            "tsdbs/victoriametrics": {"openclaw-archive"},
            "visualizers/grafana": {"openclaw-archive"},
            "vectordbs/qdrant": {"openclaw-control"},
            "graphdbs/neo4j": {"openclaw-control"},
            "reldbs/postgres": {"openclaw-control"},
            "caches/redis": {"openclaw-control"},
            "searchers/searxng": {"openclaw-control"},
            "diffusion-runners/comfyui": {"openclaw-control"},
            "acoustic-runners/stableaudio": {"openclaw-control"},
            "speech-runners/kokoro": {"openclaw-control"},
        }
        compose_files = sorted(svc_root.rglob("docker-compose.yml"))
        self.assertTrue(len(compose_files) >= len(expected_nets))
        for cf in compose_files:
            rel = cf.parent.relative_to(svc_root).as_posix()
            raw = cf.read_text(encoding="utf-8")
            self.assertFalse("openclaw-network" in raw, f"Legacy bridge in {rel}")
            doc = yaml.safe_load(raw) or {}
            svcs = doc.get("services") or {}
            has_hc = any("healthcheck" in (s or {}) for s in svcs.values())
            self.assertTrue(has_hc, f"Missing healthcheck in {rel}")
            if rel in expected_nets:
                nets = set((doc.get("networks") or {}).keys())
                self.assertEqual(nets, expected_nets[rel], f"Bridge mismatch in {rel}")

    def test_flow_securityHardening(self) -> None:
        """Verify bridge segmentation, service auth, sandboxes, and node skip."""
        svc_root = PROJECT_ROOT / "services"
        self._assertComposeHardening(svc_root)

        c4_cmp = (svc_root / "fetchers/crawl4ai/docker-compose.yml").read_text("utf-8")
        bu_cmp = (svc_root / "browsers/browseruse/docker-compose.yml").read_text("utf-8")
        self.assertFalse("ACTIVE_PROXY_KEY" in c4_cmp)
        self.assertFalse("ACTIVE_PROXY_KEY" in bu_cmp)
        self.assertTrue("CRAWL4AI_LLM_API_KEY" in c4_cmp)
        self.assertTrue("BROWSERUSE_LLM_API_KEY" in bu_cmp)

        qd_cmp = (svc_root / "vectordbs/qdrant/docker-compose.yml").read_text("utf-8")
        qd_tpl = (svc_root / "vectordbs/qdrant/.env.template").read_text("utf-8")
        self.assertTrue("QDRANT__SERVICE__API_KEY=" in qd_cmp)
        self.assertTrue("QDRANT_API_KEY=change_me_to_AUTO_PASSWORD" in qd_tpl)

        cf_cmp = (svc_root / "diffusion-runners/comfyui/docker-compose.yml").read_text("utf-8")
        cf_tpl = (svc_root / "diffusion-runners/comfyui/.env.template").read_text("utf-8")
        self.assertTrue("WEB_ENABLE_AUTH=true" in cf_cmp)
        self.assertTrue("COMFYUI_AUTH_PASSWORD=change_me_to_AUTO_PASSWORD" in cf_tpl)

        n4_cmp = (svc_root / "graphdbs/neo4j/docker-compose.yml").read_text("utf-8")
        self.assertTrue("NEO4J_apoc_export_file_enabled=false" in n4_cmp)
        self.assertTrue("NEO4J_apoc_import_file_enabled=false" in n4_cmp)
        self.assertTrue("NEO4J_dbms_security_procedures_allowlist=" in n4_cmp)

        gv_mk = (svc_root / "sandboxes/gvisor/Makefile").read_text("utf-8")
        dd_mk = (svc_root / "sandboxes/docker-dood/Makefile").read_text("utf-8")
        self.assertTrue("up:: verify-runsc" in gv_mk and "apply:: verify-runsc" in gv_mk)
        self.assertTrue("no-new-privileges:true" in dd_mk and "CapDrop" in dd_mk)

        oc_mk = (svc_root / "gateways/openclaw/Makefile").read_text("utf-8")
        self.assertTrue("#token=" in oc_mk and "?token=" not in oc_mk)
        self.assertTrue("OPENCLAW_ENABLE_TAILSCALE_SERVE" in oc_mk)

        root_mk = (PROJECT_ROOT / "Makefile").read_text("utf-8")
        inherit_mk = (PROJECT_ROOT.parent / ".Makefile.inherit").read_text("utf-8")
        self.assertTrue("NETWORK_CONTROL" in root_mk and "NETWORK_ARCHIVE" in root_mk)
        self.assertTrue("NETWORK_EXEC" in root_mk and "include ../.Makefile.inherit" in root_mk)
        self.assertFalse("\ntest:" in root_mk)
        self.assertTrue('command -v "$(NODE)"' in inherit_mk)


if __name__ == "__main__":
    unittest.main()
