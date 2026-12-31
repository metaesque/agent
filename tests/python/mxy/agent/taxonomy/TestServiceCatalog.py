"""Unit tests for mxy.agent.taxonomy.ServiceCatalog discovery and file IO."""

import io
import json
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

from mxy.agent import core, taxonomy  # HostPaths, ServiceCatalog  # noqa: E402


class TestServiceCatalog(unittest.TestCase):
    """Verifies modular JSON loading, subpath lookup, validation, and backups."""

    @staticmethod
    def _scaffoldTaxonomy(base: Path) -> Path:
        """Create synthetic agent root with tiers, planes, and proxy service."""
        root = base / "agent"
        (root / "services" / "proxies" / "litellm").mkdir(parents=True)
        (root / ".tiers.json").write_text(
            json.dumps({"tier-0": {"uid": "tier-0", "name": "Tier 0"}}),
            encoding="utf-8",
        )
        (root / ".planes.json").write_text(
            json.dumps({"control": {"uid": "control", "services": ["proxy"]}}),
            encoding="utf-8",
        )
        (root / "services" / "proxies" / ".service.json").write_text(
            json.dumps(
                {
                    "uid": "proxy",
                    "uids": "proxies",
                    "name": "Proxy",
                    "names": "Proxies",
                    "category": "Routing",
                    "purpose": "Route LLM calls",
                }
            ),
            encoding="utf-8",
        )
        (root / "services" / "proxies" / "litellm" / ".provider.json").write_text(
            json.dumps(
                {
                    "uid": "litellm",
                    "name": "LiteLLM",
                    "overview": "Unified gateway",
                    "details": ["Routes local and cloud models."],
                }
            ),
            encoding="utf-8",
        )
        (root / "services" / "proxies" / "litellm" / ".env.template").write_text(
            "LITELLM_PORT=4000\n", encoding="utf-8"
        )
        (root / "services" / "proxy").symlink_to(Path("proxies") / "litellm")
        return root

    def test_rootDir(self) -> None:
        """Return resolved agent_root bound at construction."""
        with tempfile.TemporaryDirectory() as td:
            root = self._scaffoldTaxonomy(Path(td).resolve())
            cat = taxonomy.ServiceCatalog(agent_root=root, environ={})
            self.assertEqual(cat.rootDir(), root)

    def test_loadStructure_fragments(self) -> None:
        """Reconstruct tiers, planes, and services while skipping symlinks."""
        with tempfile.TemporaryDirectory() as td:
            root = self._scaffoldTaxonomy(Path(td).resolve())
            cat = taxonomy.ServiceCatalog(agent_root=root, environ={})
            struct = cat.loadStructure()
            self.assertEqual(list(struct["services"].keys()), ["proxy"])
            self.assertIn("litellm", struct["services"]["proxy"]["providers"])
            self.assertIn("control", struct["planes"])

    def test_loadStructure_cache(self) -> None:
        """Return cached structure dictionary when file mtimes are unchanged."""
        with tempfile.TemporaryDirectory() as td:
            root = self._scaffoldTaxonomy(Path(td).resolve())
            cat = taxonomy.ServiceCatalog(agent_root=root, environ={})
            first = cat.loadStructure()
            second = cat.loadStructure()
            self.assertIs(first, second)

    def test_subpath_provider(self) -> None:
        """Resolve service plural directory, provider leaf, and base filename."""
        with tempfile.TemporaryDirectory() as td:
            root = self._scaffoldTaxonomy(Path(td).resolve())
            cat = taxonomy.ServiceCatalog(agent_root=root, environ={})
            resolved = cat.subpath(
                service="proxy", provider="litellm", base="config.yaml"
            )
            self.assertEqual(
                resolved,
                root / "services" / "proxies" / "litellm" / "config.yaml",
            )
            self.assertEqual(
                cat.subpath(subdir="docs", base="INDEX.md"),
                root / "docs" / "INDEX.md",
            )

    def test_subpath_invalid(self) -> None:
        """Raise ValueError when an unknown service UID is requested."""
        with tempfile.TemporaryDirectory() as td:
            root = self._scaffoldTaxonomy(Path(td).resolve())
            cat = taxonomy.ServiceCatalog(agent_root=root, environ={})
            with self.assertRaises(ValueError):
                cat.subpath(service="nonexistent")

    def test_validate_missing(self) -> None:
        """Report missing required metadata fields and installed templates."""
        with tempfile.TemporaryDirectory() as td:
            root = self._scaffoldTaxonomy(Path(td).resolve())
            buf = io.StringIO()
            cat = taxonomy.ServiceCatalog(agent_root=root, environ={}, stream=buf)
            clean = cat.validate(emit=True)
            self.assertTrue(clean["ok"])
            self.assertTrue("INSTALLED: litellm" in buf.getvalue())

            bad_svc = root / "services" / "caches"
            bad_svc.mkdir(parents=True)
            (bad_svc / ".service.json").write_text(
                json.dumps({"uid": "cache", "uids": "caches"}), encoding="utf-8"
            )
            dirty = taxonomy.ServiceCatalog(
                agent_root=root, environ={}, stream=io.StringIO()
            ).validate(emit=False)
            self.assertFalse(dirty["ok"])
            self.assertEqual(len(dirty["issues"]), 1)

    def test_destructure(self) -> None:
        """Decompose monolithic taxonomy dict into modular JSON files without mutation."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve() / "fresh_agent"
            root.mkdir(parents=True)
            source = {
                "tiers": {"tier-1": {"uid": "tier-1"}},
                "planes": {"compute": {"uid": "compute"}},
                "services": {
                    "runner": {
                        "uid": "runner",
                        "uids": "runners",
                        "providers": {"ollama": {"uid": "ollama"}},
                    }
                },
            }
            cat = taxonomy.ServiceCatalog(
                agent_root=root, environ={}, stream=io.StringIO()
            )
            written = cat.destructure(source, quiet=True)
            self.assertEqual(len(written), 4)
            self.assertIn("providers", source["services"]["runner"])
            reloaded = cat.loadStructure(force_reload=True)
            self.assertIn("ollama", reloaded["services"]["runner"]["providers"])

    def test_saveFile_backup(self) -> None:
        """Archive prior file version under state/agent/.versions/ before overwrite."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve() / "agent"
            root.mkdir(parents=True)
            state_dir = core.HostPaths.resolveAgentStateDir(root, environ={})
            cat = taxonomy.ServiceCatalog(
                agent_root=root, environ={}, stream=io.StringIO()
            )
            target = cat.saveFile("docs/NOTE.md", "v1\n", backup=True, quiet=True)
            self.assertEqual(target.read_text(encoding="utf-8"), "v1\n")
            cat.saveFile("docs/NOTE.md", "v2\n", backup=True, quiet=True)
            self.assertEqual(target.read_text(encoding="utf-8"), "v2\n")
            self.assertFalse((root / ".versions").exists())
            backups = list((state_dir / ".versions" / "docs").glob("NOTE.md.*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "v1\n")


if __name__ == "__main__":
    unittest.main()
