"""Unit tests for mxy.agent.services.VllmPuller image and shard staging."""

import io
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import services  # VllmPuller  # noqa: E402


class TestVllmPuller(unittest.TestCase):
    """Verify formatting, config loading, peer discovery, and offline staging."""

    @staticmethod
    def _scaffoldAgent(base: Path) -> Tuple[Path, Path]:
        """Build synthetic nested agent_root and state/agent directories."""
        parent = base / "mc"
        agent_root = parent / "workspace" / "src" / "projects" / "agent"
        (agent_root / "services" / "runners" / "vllm").mkdir(parents=True)
        (agent_root / "bin").mkdir(parents=True)
        (agent_root / "project.json").write_text('{"name":"agent"}\n', encoding="utf-8")
        state_root = parent / "state" / "agent"
        (state_root / "services" / "runners" / "vllm").mkdir(parents=True)
        return agent_root, state_root

    def test_formatBytes(self) -> None:
        """Format B, KB, MB, and GB byte quantities accurately."""
        self.assertEqual(services.VllmPuller.formatBytes(512), "512 B")
        self.assertEqual(services.VllmPuller.formatBytes(2048), "2.0 KB")
        self.assertEqual(services.VllmPuller.formatBytes(5 * 1024**2), "5.0 MB")
        self.assertEqual(services.VllmPuller.formatBytes(2 * 1024**3), "2.00 GB")

    def test_formatEta(self) -> None:
        """Format seconds, minutes, and hours into compact ETA strings."""
        self.assertEqual(services.VllmPuller.formatEta(45), "45s")
        self.assertEqual(services.VllmPuller.formatEta(125), "2m05s")
        self.assertEqual(services.VllmPuller.formatEta(3665), "1h01m")

    def test_parseImageRef(self) -> None:
        """Split registry ports, image paths, and optional tags cleanly."""
        self.assertEqual(
            services.VllmPuller.parseImageRef("eugr/spark-vllm:v0.19"),
            ("eugr/spark-vllm", "v0.19"),
        )
        self.assertEqual(
            services.VllmPuller.parseImageRef("localhost:5000/vllm/runner"),
            ("localhost:5000/vllm/runner", "latest"),
        )

    def test_loadConfig(self) -> None:
        """Prefer environ over state vllm .env over root state .env."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, state_root = self._scaffoldAgent(base)
            (state_root / ".env").write_text(
                "VLLM_PORT=8001\nVLLM_MODEL_ID=org/root-model\n",
                encoding="utf-8",
            )
            (state_root / "services" / "runners" / "vllm" / ".env").write_text(
                "VLLM_MODEL_ID=org/service-model\nVLLM_TP_SIZE=2\n",
                encoding="utf-8",
            )
            puller = services.VllmPuller(
                agent_root=agent_root,
                environ={
                    "VLLM_TP_SIZE": "4",
                    "METACLAW_SECRETS_DIR": str(base / "secrets"),
                },
            )
            cfg = puller.loadConfig()
            self.assertEqual(cfg["VLLM_TP_SIZE"], "4")
            self.assertEqual(cfg["VLLM_MODEL_ID"], "org/service-model")
            self.assertEqual(cfg["VLLM_PORT"], "8001")

    def test_formatShellEnv(self) -> None:
        """Emit quoted export lines strictly for allowed VLLM/HF/MESH keys."""
        rendered = services.VllmPuller.formatShellEnv(
            {
                "VLLM_MODEL_ID": "org/model one",
                "HF_TOKEN": "tok'quote",
                "UNRELATED_KEY": "skip",
            }
        )
        self.assertTrue("export VLLM_MODEL_ID='org/model one'" in rendered)
        self.assertTrue("export HF_TOKEN=" in rendered)
        self.assertFalse("UNRELATED_KEY" in rendered)

    def test_parseDockerEvent(self) -> None:
        """Accumulate layer progress and emit receipt on Download complete."""
        layers: dict[str, dict[str, object]] = {}
        dl_evt = {
            "id": "abcdef012345",
            "status": "Downloading",
            "progressDetail": {"current": 1024 * 1024, "total": 2 * 1024 * 1024},
        }
        self.assertIsNone(
            services.VllmPuller.parseDockerEvent(dl_evt, layers, 100.0)
        )
        done_evt = {"id": "abcdef012345", "status": "Download complete"}
        receipt = services.VllmPuller.parseDockerEvent(done_evt, layers, 102.0)
        self.assertIsNotNone(receipt)
        self.assertTrue("Layer abcdef012345" in str(receipt))
        with self.assertRaises(RuntimeError):
            services.VllmPuller.parseDockerEvent({"error": "denied"}, layers, 103.0)

    def test_discoverPeerRoots(self) -> None:
        """Prioritize /mnt/cluster/ext peer hub_local mounts over legacy paths."""
        with tempfile.TemporaryDirectory() as td:
            cluster = Path(td).resolve() / "mnt" / "cluster"
            ext_direct = cluster / "ext" / "huggingface" / "hub_local"
            ext_peer = cluster / "ext" / "spark2" / "huggingface" / "hub_local"
            legacy_peer = (
                cluster / "spark1" / "external" / "metaclaw" / "huggingface" / "hub_local"
            )
            for p in (ext_direct, ext_peer, legacy_peer):
                p.mkdir(parents=True)
            roots = services.VllmPuller.discoverPeerRoots(cluster_root=cluster)
            self.assertEqual(roots, [ext_direct, ext_peer, legacy_peer])

    def test_copyFromPeerCache(self) -> None:
        """Mirror completed peer shards and .complete_sha while skipping .part."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            peer_root = base / "peer" / "hub_local"
            src_repo = peer_root / "org" / "demo"
            src_repo.mkdir(parents=True)
            (src_repo / "config.json").write_text('{"arch":"demo"}\n', encoding="utf-8")
            (src_repo / "weights.bin").write_bytes(b"abc123")
            (src_repo / "stale.part").write_bytes(b"partial")
            (src_repo / ".complete_sha").write_text("deadbeef1234\n", encoding="utf-8")

            dest_repo = base / "local" / "hub_local" / "org" / "demo"
            out = io.StringIO()
            puller = services.VllmPuller(agent_root=base, environ={}, stream=out)
            copied = puller.copyFromPeerCache("org/demo", dest_repo, [peer_root])
            self.assertTrue(copied)
            self.assertEqual((dest_repo / "weights.bin").read_bytes(), b"abc123")
            self.assertEqual(
                (dest_repo / ".complete_sha").read_text(encoding="utf-8").strip(),
                "deadbeef1234",
            )
            self.assertFalse((dest_repo / "stale.part").exists())

    def test_pullHfModel_cached(self) -> None:
        """Return immediately when local .complete_sha and config.json exist."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            hf_root = base / "hf"
            dest = hf_root / "hub_local" / "org" / "cached"
            dest.mkdir(parents=True)
            (dest / "config.json").write_text("{}\n", encoding="utf-8")
            (dest / ".complete_sha").write_text("1234567890ab\n", encoding="utf-8")
            out = io.StringIO()
            puller = services.VllmPuller(agent_root=base, environ={}, stream=out)
            res = puller.pullHfModel("org/cached", hf_root, peer_roots=[])
            self.assertEqual(res, dest)
            self.assertTrue("already staged locally" in out.getvalue())

    def test_pullHfModel_peer(self) -> None:
        """Stage model from peer_roots without issuing Hugging Face HTTP calls."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            peer_root = base / "mnt" / "cluster" / "ext" / "spark2" / "huggingface" / "hub_local"
            src = peer_root / "org" / "peer-model"
            src.mkdir(parents=True)
            (src / "config.json").write_text('{"ok":true}\n', encoding="utf-8")
            (src / ".complete_sha").write_text("feedface1234\n", encoding="utf-8")
            hf_root = base / "local_hf"
            out = io.StringIO()
            puller = services.VllmPuller(agent_root=base, environ={}, stream=out)
            res = puller.pullHfModel("org/peer-model", hf_root, peer_roots=[peer_root])
            self.assertEqual(res, hf_root / "hub_local" / "org" / "peer-model")
            self.assertTrue((res / "config.json").is_file())


if __name__ == "__main__":
    unittest.main()
