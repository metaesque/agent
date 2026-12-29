"""Unit tests for mxy.agent.taxonomy.DocCompiler Markdown and HTML generation."""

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

from mxy.agent import taxonomy  # DocCompiler, ServiceCatalog  # noqa: E402


class TestDocCompiler(unittest.TestCase):
    """Verifies list normalization, HTML guide rendering, and catalog docs."""

    @staticmethod
    def _scaffoldCatalog(base: Path) -> tuple[Path, taxonomy.ServiceCatalog]:
        """Create synthetic agent taxonomy with planes, tiers, and one provider."""
        root = base / "agent"
        prov_dir = root / "services" / "proxies" / "litellm"
        prov_dir.mkdir(parents=True)
        (root / ".tiers.json").write_text(
            json.dumps(
                {
                    "tier-0": {
                        "uid": "tier-0",
                        "name": "Tier 0",
                        "setup": "Single laptop",
                        "benefit": "Zero extra hardware",
                    }
                }
            ),
            encoding="utf-8",
        )
        (root / ".planes.json").write_text(
            json.dumps(
                {
                    "control": {
                        "uid": "control",
                        "name": "Control Plane",
                        "aka": "Master",
                        "services": ["proxy"],
                    }
                }
            ),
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
                    "purpose": "Unified LLM routing",
                }
            ),
            encoding="utf-8",
        )
        (prov_dir / ".provider.json").write_text(
            json.dumps(
                {
                    "uid": "litellm",
                    "name": "LiteLLM",
                    "overview": "OpenAI-compatible proxy",
                    "details": ["Routes requests across Ollama and cloud APIs."],
                    "diagnostics": "Verify port 4000 responds.",
                }
            ),
            encoding="utf-8",
        )
        cat = taxonomy.ServiceCatalog(
            agent_root=root, environ={}, stream=io.StringIO()
        )
        return root, cat

    def test_normalizeLists(self) -> None:
        """Expand 2-space nested list bullets to 4 spaces without touching top."""
        raw = "* Top\n  * Nested\n    * Already four\n"
        norm = taxonomy.DocCompiler.normalizeLists(raw)
        self.assertEqual(norm, "* Top\n    * Nested\n    * Already four\n")

    def test_parseAst(self) -> None:
        """Return True when parsing valid Markdown headings and list items."""
        with tempfile.TemporaryDirectory() as td:
            _, cat = self._scaffoldCatalog(Path(td).resolve())
            comp = taxonomy.DocCompiler(catalog=cat)
            self.assertTrue(comp.parseAst("# Title\n\n* Item 1\n"))

    def test_toHtml_banners(self) -> None:
        """Include dark-mode CSS, escaped title, and hashchange banner logic."""
        with tempfile.TemporaryDirectory() as td:
            _, cat = self._scaffoldCatalog(Path(td).resolve())
            comp = taxonomy.DocCompiler(
                catalog=cat, converter=lambda txt: f"converted:{len(txt)}"
            )
            rendered = comp.toHtml("# Guide\n", title="index.md")
            self.assertTrue("index.md" in rendered)
            self.assertTrue("applyBanners" in rendered)
            self.assertTrue("diagnostic-checks" in rendered)
            self.assertTrue("converted:" in rendered)

    def test_compileFile_html(self) -> None:
        """Compile a relative Markdown path into a sibling HTML document."""
        with tempfile.TemporaryDirectory() as td:
            root, cat = self._scaffoldCatalog(Path(td).resolve())
            md_path = root / "docs" / "index.md"
            md_path.parent.mkdir(parents=True)
            md_path.write_text("# Welcome\n\nHello cluster.\n", encoding="utf-8")
            comp = taxonomy.DocCompiler(catalog=cat)
            out_path = comp.compileFile("docs/index.md", write_html=True, quiet=True)
            self.assertEqual(out_path, root / "docs" / "index.html")
            self.assertTrue(out_path.is_file() if out_path else False)

    def test_compileFile_ast(self) -> None:
        """Validate AST without writing HTML and raise on missing input files."""
        with tempfile.TemporaryDirectory() as td:
            root, cat = self._scaffoldCatalog(Path(td).resolve())
            md_path = root / "docs" / "check.md"
            md_path.parent.mkdir(parents=True)
            md_path.write_text("# Check\n", encoding="utf-8")
            comp = taxonomy.DocCompiler(catalog=cat)
            self.assertIsNone(
                comp.compileFile("docs/check.md", write_html=False, quiet=True)
            )
            self.assertFalse((root / "docs" / "check.html").exists())
            with self.assertRaises(FileNotFoundError):
                comp.compileFile("docs/missing.md")

    def test_compileCatalog_full(self) -> None:
        """Generate docs/legacy registries and provider index files."""
        with tempfile.TemporaryDirectory() as td:
            root, cat = self._scaffoldCatalog(Path(td).resolve())
            comp = taxonomy.DocCompiler(catalog=cat)
            written = comp.compileCatalog(quiet=True)
            self.assertEqual(len(written), 5)
            self.assertTrue((root / "docs" / "legacy" / "PLANES.md").is_file())
            self.assertTrue((root / "docs" / "legacy" / "TIERS.md").is_file())
            svc_text = (
                root / "docs" / "legacy" / "SERVICES.md"
            ).read_text(encoding="utf-8")
            self.assertTrue("services/proxies/" in svc_text)
            prov_md = (
                root / "services" / "proxies" / "litellm" / "index.md"
            ).read_text(encoding="utf-8")
            self.assertTrue("Verify port 4000 responds." in prov_md)

    def test_compileCatalog_template(self) -> None:
        """Substitute __DIAGNOSTICS__ placeholder inside index.template.md."""
        with tempfile.TemporaryDirectory() as td:
            root, cat = self._scaffoldCatalog(Path(td).resolve())
            tpl = (
                root
                / "services"
                / "proxies"
                / "litellm"
                / "index.template.md"
            )
            tpl.write_text(
                "# Custom LiteLLM\n\n__DIAGNOSTICS__\nFooter.\n",
                encoding="utf-8",
            )
            comp = taxonomy.DocCompiler(catalog=cat)
            comp.compileCatalog(quiet=True)
            prov_md = (tpl.parent / "index.md").read_text(encoding="utf-8")
            self.assertTrue("Custom LiteLLM" in prov_md)
            self.assertFalse("__DIAGNOSTICS__" in prov_md)
            self.assertTrue("Diagnostic Checks (proxy litellm)" in prov_md)


if __name__ == "__main__":
    unittest.main()
