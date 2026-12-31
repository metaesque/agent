"""Unit tests for mxy.agent.services.GatewayConfigPatcher."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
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

from mxy.agent import core  # SecretStore  # noqa: E402
from mxy.agent import services  # GatewayConfigPatcher  # noqa: E402


class TestGatewayConfigPatcher(unittest.TestCase):
    """Verifies gateway token checks, TLS policy, plugins, and scratch paths."""

    @staticmethod
    def _scaffold(
        base: Path, ts_stdout: str = ""
    ) -> tuple[Path, Path, core.SecretStore, services.GatewayConfigPatcher]:
        """Build isolated synthetic workspace, routing modules, and patcher."""
        agent_root = base / "workspace" / "src" / "projects" / "agent"
        mod_dir = (
            agent_root
            / "services"
            / "gateways"
            / "openclaw"
            / "modules"
            / "routing"
        )
        mod_dir.mkdir(parents=True, exist_ok=True)
        (mod_dir / "lexical_predictive.js").write_text(
            "export default function register() {}\n", encoding="utf-8"
        )
        (mod_dir / "semantic_predictive.js").write_text(
            "import './lexical_predictive.js';\n", encoding="utf-8"
        )
        store = core.SecretStore(
            agent_root=agent_root,
            secrets_dir=base / "home" / ".config" / "mxy" / "agent",
            environ={},
        )

        def fakeTs(*_args, **_kwargs) -> subprocess.CompletedProcess:
            if not ts_stdout:
                raise OSError("tailscale absent")
            return subprocess.CompletedProcess([], 0, stdout=ts_stdout, stderr="")

        patcher = services.GatewayConfigPatcher(
            agent_root=agent_root,
            secret_store=store,
            environ={},
            tailscale_runner=fakeTs,
        )
        return agent_root, base / "workspace", store, patcher

    def test_resolveAgentTools(self) -> None:
        """Map aliases to registered tools and downgrade zero-match specs."""
        cls = services.GatewayConfigPatcher
        minimal, pruned = cls.resolveAgentTools([{"name": "modify_calendar"}])
        self.assertEqual(minimal, {"profile": "minimal"})
        self.assertEqual(pruned, ["modify_calendar"])

        dev_cfg, dev_pruned = cls.resolveAgentTools(
            [
                {"name": "run_test_suite"},
                {"name": "read_workspace_file"},
                {"name": "write_workspace_file"},
                {"name": "sessions_send"},
            ]
        )
        self.assertEqual(dev_cfg["profile"], "full")
        self.assertEqual(
            dev_cfg["allow"], ["exec", "read", "write", "edit", "sessions_send"]
        )
        self.assertEqual(dev_cfg["deny"], ["sessions_spawn"])
        self.assertEqual(dev_pruned, [])

    def test_resolveGatewayToken_reject(self) -> None:
        """Fail closed on missing, placeholder, poisoned, bypass, or proxy token."""
        cls = services.GatewayConfigPatcher
        bad_cases = (
            {},
            {"OPENCLAW_GATEWAY_TOKEN": "change_me_to_AUTO_PASSWORD"},
            {"OPENCLAW_GATEWAY_TOKEN": "TEARDOWN_DUMMY_VALUE"},
            {"OPENCLAW_GATEWAY_TOKEN": "metaclaw_secure_bypass_token"},
            {
                "OPENCLAW_GATEWAY_TOKEN": "sk-shared-key",
                "ACTIVE_PROXY_KEY": "sk-shared-key",
            },
        )
        for case in bad_cases:
            with self.assertRaises(ValueError):
                cls.resolveGatewayToken(case)

    def test_resolveGatewayToken_valid(self) -> None:
        """Accept dedicated OPENCLAW_GATEWAY_TOKEN distinct from proxy key."""
        tok = services.GatewayConfigPatcher.resolveGatewayToken(
            {
                "OPENCLAW_GATEWAY_TOKEN": "gw-dedicated-token-123",
                "ACTIVE_PROXY_KEY": "sk-proxy-only",
            }
        )
        self.assertEqual(tok, "gw-dedicated-token-123")

    def test_applyBaselineConfig_https(self) -> None:
        """Disable allowInsecureAuth when an HTTPS origin exists."""
        ts_json = json.dumps(
            {
                "Self": {
                    "TailscaleIPs": ["100.64.0.10"],
                    "DNSName": "control.tailnet.ts.net.",
                }
            }
        )
        with tempfile.TemporaryDirectory() as td:
            _, _, _, patcher = self._scaffold(Path(td).resolve(), ts_stdout=ts_json)
            data: dict = {}
            patcher.applyBaselineConfig(
                data,
                {
                    "OPENCLAW_GATEWAY_TOKEN": "gw-secret-01",
                    "ACTIVE_PROXY_KEY": "sk-proxy-01",
                },
            )
            cui = data["gateway"]["controlUi"]
            self.assertFalse(cui["allowInsecureAuth"])
            self.assertTrue("https://control.tailnet.ts.net" in cui["allowedOrigins"])
            self.assertEqual(data["gateway"]["auth"]["token"], "gw-secret-01")
            self.assertEqual(
                data["models"]["providers"]["openai"]["apiKey"], "sk-proxy-01"
            )
            self.assertEqual(
                data["models"]["providers"]["litellm"]["apiKey"], "sk-proxy-01"
            )
            mc = data["plugins"]["entries"]["metaclaw-routing"]
            self.assertTrue(mc["hooks"]["allowConversationAccess"])

    def test_applyBaselineConfig_http(self) -> None:
        """Allow local insecure auth only when no HTTPS origin is configured."""
        with tempfile.TemporaryDirectory() as td:
            _, _, _, patcher = self._scaffold(Path(td).resolve(), ts_stdout="")
            data: dict = {}
            patcher.applyBaselineConfig(
                data,
                {
                    "OPENCLAW_GATEWAY_TOKEN": "gw-secret-02",
                    "ACTIVE_PROXY_KEY": "sk-proxy-02",
                },
            )
            self.assertTrue(data["gateway"]["controlUi"]["allowInsecureAuth"])

    def test_provisionPlugin(self) -> None:
        """Write routing plugins strictly under state config_dir/extensions."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            _, ws, _, patcher = self._scaffold(base)
            cfg_dir = base / "state" / "agent" / "openclaw" / "config"
            p_dir = patcher.provisionPlugin("semantic_predictive", cfg_dir)
            self.assertEqual(p_dir, cfg_dir / "extensions" / "metaclaw-routing")
            self.assertTrue((p_dir / "openclaw.plugin.json").is_file())
            self.assertTrue((p_dir / "index.ts").is_file())
            self.assertTrue((p_dir / "lexical_predictive.js").is_file())
            self.assertFalse((ws / ".openclaw").exists())

    def test_discoverAgents(self) -> None:
        """Provision per-agent scratch outside workspace and preserve default."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            _, ws, _, patcher = self._scaffold(base)
            (ws / "agents" / "software").mkdir(parents=True)
            (ws / "agents" / "orchestrator.yaml").write_text(
                yaml.safe_dump(
                    {
                        "name": "orchestrator",
                        "default": True,
                        "model": "medium-model",
                        "tools": [{"name": "sessions_send"}],
                        "routing": {"is_lead": True, "skill_signature": "Plan"},
                    }
                ),
                encoding="utf-8",
            )
            (ws / "agents" / "software" / "dev.yaml").write_text(
                yaml.safe_dump(
                    {
                        "name": "dev",
                        "model": "complex-model",
                        "tools": [{"name": "read_workspace_file"}],
                        "routing": {"is_lead": False, "skill_signature": "Code"},
                    }
                ),
                encoding="utf-8",
            )
            cfg_dir = base / "state" / "agent" / "config"
            p_dir = patcher.provisionPlugin("lexical_predictive", cfg_dir)
            scratch_dir = base / "state" / "agent" / "scratch"
            litellm_dir = base / "state" / "agent" / "litellm"
            data: dict = {}
            cnt = patcher.discoverAgents(
                data, ws, p_dir, litellm_dir, scratch_dir, granularity="flat"
            )
            self.assertEqual(cnt, 2)
            by_id = {e["id"]: e for e in data["agents"]["list"]}
            self.assertTrue(by_id["orchestrator"]["default"])
            self.assertEqual(
                by_id["orchestrator"]["workspace"], "~/.openclaw/scratch/orchestrator"
            )
            self.assertEqual(
                by_id["software_dev"]["workspace"], "~/.openclaw/scratch/software_dev"
            )
            self.assertTrue((scratch_dir / "orchestrator").is_dir())
            self.assertTrue((scratch_dir / "software_dev").is_dir())
            self.assertFalse((ws / "agents" / "software" / "dev").exists())
            self.assertTrue((p_dir / "routing_meta.json").is_file())
            self.assertTrue((litellm_dir / "utterances-agents.yaml").is_file())
            self.assertFalse((ws / ".openclaw").exists())

    def test_scrubLegacyPluginPaths(self) -> None:
        """Drop obsolete openclaw.config.js paths while keeping custom paths."""
        data = {
            "plugins": {
                "load": {
                    "paths": [
                        "/home/node/.openclaw/openclaw.config.js",
                        "/custom/plugin.js",
                    ]
                }
            }
        }
        services.GatewayConfigPatcher.scrubLegacyPluginPaths(data, {})
        self.assertEqual(data["plugins"]["load"]["paths"], ["/custom/plugin.js"])

    def test_patch(self) -> None:
        """Execute end-to-end config, plugin, and scratch state patching."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, ws, store, patcher = self._scaffold(base)
            store.saveScope(
                agent_root / "services" / "gateways" / "openclaw",
                {"OPENCLAW_GATEWAY_TOKEN": "gw-e2e-token-99"},
            )
            store.saveScope(
                agent_root / "services" / "proxies" / "litellm",
                {"ACTIVE_PROXY_KEY": "sk-e2e-proxy-99"},
            )
            (ws / "agents").mkdir(parents=True, exist_ok=True)
            (ws / "agents" / "orchestrator.yaml").write_text(
                yaml.safe_dump({"name": "orchestrator", "default": True}),
                encoding="utf-8",
            )
            res = patcher.patch()
            cfg = json.loads(Path(res["config_path"]).read_text(encoding="utf-8"))
            self.assertEqual(res["agent_count"], 1)
            self.assertEqual(cfg["gateway"]["auth"]["token"], "gw-e2e-token-99")
            self.assertTrue(Path(res["scratch_dir"], "orchestrator").is_dir())
            self.assertFalse((ws / ".openclaw").exists())


if __name__ == "__main__":
    unittest.main()
