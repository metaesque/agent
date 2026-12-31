"""Zero-CWD Markdown registry generator and dark-themed HTML guide compiler."""

import html
from pathlib import Path
import re
import textwrap
from typing import Any, Callable, Dict, List, Mapping, Optional

from mxy.agent import core  # HostPaths
from mxy.core import platform  # AtomicUtf8Io

from .ServiceCatalog import ServiceCatalog

LT = "\x3c"
GT = "\x3e"
MarkdownConverter = Callable[[str], str]


class DocCompiler:
    """Compiles service taxonomy Markdown registries and styled HTML guides."""

    UNDER_INDENTED_LIST_RE: re.Pattern[str] = re.compile(
        r"^[ \t\xa0]{1,3}([-*+]\s)", flags=re.MULTILINE
    )

    def __init__(
        self,
        catalog: Optional[ServiceCatalog] = None,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
        converter: Optional[MarkdownConverter] = None,
    ) -> None:
        """Bind ServiceCatalog or agent_root for zero-CWD documentation builds."""
        self.catalog: ServiceCatalog = catalog or ServiceCatalog(
            agent_root=agent_root, environ=environ
        )
        self._converter: Optional[MarkdownConverter] = converter

    @classmethod
    def normalizeLists(cls, raw_text: str) -> str:
        """Indent 1-to-3-space Markdown list markers to 4 spaces for sane_lists."""
        return cls.UNDER_INDENTED_LIST_RE.sub(r"    \1", raw_text or "")

    @staticmethod
    def _fallbackHtml(norm_text: str) -> str:
        """Render escaped Markdown lines when python-markdown is unavailable."""
        blocks: List[str] = []
        for raw_line in norm_text.splitlines():
            stripped = raw_line.strip()
            if not stripped:
                continue
            if stripped.startswith("### "):
                txt = html.escape(stripped[4:].strip())
                blocks.append(f"{LT}h3{GT}{txt}{LT}/h3{GT}")
            elif stripped.startswith("## "):
                txt = html.escape(stripped[3:].strip())
                blocks.append(f"{LT}h2{GT}{txt}{LT}/h2{GT}")
            elif stripped.startswith("# "):
                txt = html.escape(stripped[2:].strip())
                blocks.append(f"{LT}h1{GT}{txt}{LT}/h1{GT}")
            else:
                blocks.append(f"{LT}p{GT}{html.escape(raw_line)}{LT}/p{GT}")
        return "\n".join(blocks)

    def _convertBody(self, raw_text: str) -> str:
        """Convert normalized Markdown text to an HTML body fragment."""
        norm = self.normalizeLists(raw_text)
        if self._converter is not None:
            return self._converter(norm)
        try:
            import markdown as md_lib  # type: ignore[import-untyped]
        except ImportError:
            return self._fallbackHtml(norm)
        engine = md_lib.Markdown(
            extensions=["tables", "fenced_code", "sane_lists"]
        )
        return str(engine.convert(norm))

    def parseAst(self, raw_text: str) -> bool:
        """Validate Markdown text by converting it through the AST parser."""
        _ = self._convertBody(raw_text)
        return True

    def toHtml(self, raw_text: str, title: str = "Generated") -> str:
        """Render Markdown text into a standalone dark-themed HTML document."""
        html_body = self._convertBody(raw_text)
        safe_title = html.escape(str(title or "Generated"))
        css_lines = (
            "    body { font-family: -apple-system, BlinkMacSystemFont, "
            '"Segoe UI", Roboto, Helvetica, Arial, sans-serif; '
            "background-color: #1e1e1e; color: #d4d4d4; max-width: 800px; "
            "margin: 0 auto; padding: 40px 20px 80vh 20px; line-height: 1.6; }",
            "    h1 { color: #569cd6; border-bottom: 1px solid #333; "
            "padding-bottom: 10px; scroll-margin-top: 80px; }",
            "    h2 { color: #4ec9b0; margin-top: 30px; border-bottom: 1px "
            "solid #333; padding-bottom: 5px; scroll-margin-top: 80px; }",
            "    h3 { color: #ce9178; margin-top: 25px; scroll-margin-top: 80px; }",
            "    .guide { background-color: #252526; padding: 20px; "
            "border-left: 4px solid #4ec9b0; margin-bottom: 30px; }",
            "    pre { background-color: #000; padding: 15px; border-radius: 6px; "
            "font-family: 'Courier New', Courier, monospace; border: 1px solid "
            "#333; overflow-x: auto; color: #dcdcaa; }",
            "    code { background-color: #333; padding: 2px 4px; "
            "border-radius: 4px; color: #ce9178; font-family: monospace; }",
            "    pre code { background-color: transparent; padding: 0; }",
            "    a { color: #569cd6; text-decoration: none; }",
            "    a:hover { text-decoration: underline; }",
            "    table { border-collapse: collapse; width: 100%; margin-bottom: 20px; }",
            "    th, td { border: 1px solid #333; padding: 8px; text-align: left; }",
            "    th { background-color: #252526; color: #4ec9b0; }",
            "    ul, ol { padding-left: 20px; }",
            "    li { margin-bottom: 5px; }",
        )
        js_lines = (
            "    function applyBanners() {",
            "      var existing = document.getElementById('meta-banner');",
            "      if (existing) existing.remove();",
            "      if (window.location.hash.includes('env.vars')) {",
            "        var b1 = document.createElement('div');",
            "        b1.id = 'meta-banner';",
            f"        b1.innerHTML = '&#9432; {LT}strong{GT}PRE-FLIGHT CHECK:{LT}/strong{GT} "
            "This page is informational only. Review the service overview and return to your terminal.';",
            "        b1.style = 'background-color: #0e639c; color: white; padding: 10px; "
            "text-align: center; font-weight: bold; position: sticky; top: 0; z-index: 1000; "
            "margin-bottom: 20px; border-radius: 4px;';",
            "        document.body.insertBefore(b1, document.body.firstChild);",
            "      } else if (window.location.hash.includes('diagnostic-checks')) {",
            "        var b2 = document.createElement('div');",
            "        b2.id = 'meta-banner';",
            f"        b2.innerHTML = '&#9432; {LT}strong{GT}BOOT SEQUENCE:{LT}/strong{GT} "
            f"Scroll down to {LT}strong{GT}Diagnostic Checks{LT}/strong{GT} and verify your terminal output.';",
            "        b2.style = 'background-color: #d7ba7d; color: black; padding: 10px; "
            "text-align: center; font-weight: bold; position: sticky; top: 0; z-index: 1000; "
            "margin-bottom: 20px; border-radius: 4px;';",
            "        document.body.insertBefore(b2, document.body.firstChild);",
            "        setTimeout(function() { var el = document.getElementById('diagnostic-checks'); "
            'if (el) el.scrollIntoView({behavior: "smooth"}); }, 200);',
            "      }",
            "    }",
            "    window.addEventListener('load', applyBanners);",
            "    window.addEventListener('hashchange', applyBanners);",
        )
        lines = [
            f"{LT}!DOCTYPE html{GT}",
            f'{LT}html lang="en"{GT}',
            f"{LT}head{GT}",
            f'  {LT}meta charset="UTF-8"{GT}',
            f'  {LT}meta name="viewport" content="width=device-width, initial-scale=1.0"{GT}',
            f"  {LT}title{GT}{safe_title}{LT}/title{GT}",
            f"  {LT}style{GT}",
            *css_lines,
            f"  {LT}/style{GT}",
            f"  {LT}script{GT}",
            *js_lines,
            f"  {LT}/script{GT}",
            f"{LT}/head{GT}",
            f"{LT}body{GT}",
            f"  {html_body}",
            f"{LT}/body{GT}",
            f"{LT}/html{GT}",
        ]
        return "\n".join(lines)

    def compileFile(
        self,
        input_path: str | Path,
        write_html: bool = False,
        backup: bool = True,
        quiet: bool = False,
    ) -> Optional[Path]:
        """Parse a Markdown file and optionally write its sibling HTML file."""
        cand = Path(input_path).expanduser()
        src_path = (
            cand.resolve()
            if cand.is_absolute()
            else (self.catalog.rootDir() / cand).resolve()
        )
        if not src_path.is_file():
            raise FileNotFoundError(f"Error: {input_path} not found.")
        raw_text = platform.AtomicUtf8Io.readText(src_path)
        if not write_html:
            self.parseAst(raw_text)
            return None
        rendered = self.toHtml(raw_text, title=src_path.name)
        out_path = src_path.with_suffix(".html")
        return self.catalog.saveFile(
            out_path, rendered, backup=backup, quiet=quiet
        )

    @staticmethod
    def _buildPlanesMd(planes: Mapping[str, Any]) -> str:
        """Render PLANES.md content from the taxonomy planes dictionary."""
        lines = [
            "# MetaClaw Hardware Planes\n",
            "The MetaClaw architecture isolates infrastructure into functional "
            "planes based on their resource utilization profiles and security "
            "trust levels.\n",
        ]
        for plane in planes.values():
            if not isinstance(plane, Mapping):
                continue
            lines.append(f"## {plane.get('name', '')} {{#{plane.get('uid', '')}}}")
            lines.append("")
            for field, label in (
                ("aka", "Aka"),
                ("profile", "Profile"),
                ("justification", "Justification"),
            ):
                if plane.get(field):
                    bullet = f"* **{label}**: {plane[field]}"
                    lines.append(
                        textwrap.fill(bullet, width=80, subsequent_indent="  ")
                    )
            if plane.get("services"):
                svcs = ", ".join(str(s) for s in plane["services"])
                lines.append(
                    textwrap.fill(
                        f"* **Services**: {svcs}",
                        width=80,
                        subsequent_indent="  ",
                    )
                )
            lines.append("")
            recs = plane.get("hardware_recommendations")
            if isinstance(recs, list) and recs:
                lines.append(
                    f"### Hardware Recommendations for {plane.get('name', '')}\n"
                )
                for hw in recs:
                    if not isinstance(hw, Mapping):
                        continue
                    lines.append(f"#### {hw.get('name', '')}")
                    lines.append(f"* **Price**: {hw.get('price', '')}")
                    lines.append(f"* **Specs**: {hw.get('specs', '')}")
                    lines.append(f"* **URL**: [Link]({hw.get('url', '')})")
                    for h_key, h_lbl in (
                        ("strengths", "Strengths"),
                        ("weaknesses", "Weaknesses"),
                    ):
                        lines.append(
                            textwrap.fill(
                                f"* **{h_lbl}**: {hw.get(h_key, '')}",
                                width=80,
                                subsequent_indent="  ",
                            )
                        )
                    lines.append("")
        return "\n".join(lines)

    @staticmethod
    def _buildTiersMd(tiers: Mapping[str, Any]) -> str:
        """Render TIERS.md content from the taxonomy tiers dictionary."""
        lines = [
            "# MetaClaw Architectural Tiers\n",
            "A Tier represents a discrete stage in the growth of your overall "
            "local cluster. It dictates the scale of hardware deployed across "
            "the planes.\n",
        ]
        for tier in tiers.values():
            if not isinstance(tier, Mapping):
                continue
            lines.append(f"## {tier.get('name', '')} {{#{tier.get('uid', '')}}}")
            lines.append("")
            for field, label in (("setup", "Setup"), ("benefit", "Benefit")):
                if tier.get(field):
                    lines.append(
                        textwrap.fill(
                            f"* **{label}**: {tier[field]}",
                            width=80,
                            subsequent_indent="  ",
                        )
                    )
            lines.append("")
        return "\n".join(lines)

    @staticmethod
    def _buildServicesMd(services: Mapping[str, Any]) -> str:
        """Render SERVICES.md content grouped by service category."""
        categories: Dict[str, List[Mapping[str, Any]]] = {}
        for svc in services.values():
            if not isinstance(svc, Mapping):
                continue
            cat = str(svc.get("category") or "Uncategorized")
            categories.setdefault(cat, []).append(svc)

        lines = [
            "# MetaClaw Service Registry\n",
            "This document serves as the canonical registry categorizing and "
            "explaining the purpose of every infrastructure service supported "
            "by the framework.\n",
        ]
        for cat, svcs in categories.items():
            lines.append(f"## {cat}\n")
            for svc in svcs:
                uids = str(svc.get("uids") or svc.get("uid") or "")
                lines.append(f"### {svc.get('name', '')} {{#{uids}}}")
                lines.append("")
                lines.append(f"* **Path**: services/{uids}/")
                lines.append(
                    textwrap.fill(
                        f"* **Purpose**: {svc.get('purpose', '')}",
                        width=80,
                        subsequent_indent="  ",
                    )
                )
                providers = svc.get("providers") or {}
                p_names = [
                    str(p.get("name"))
                    for p in providers.values()
                    if isinstance(p, Mapping) and p.get("name")
                ]
                opt_txt = (
                    f"* **Options**: {', '.join(p_names)}."
                    if p_names
                    else "* **Options**: None currently defined."
                )
                lines.append(
                    textwrap.fill(opt_txt, width=80, subsequent_indent="  ")
                    + "\n"
                )
        return "\n".join(lines)

    def _renderProviderMd(
        self, svc: Mapping[str, Any], p_uid: str, provider: Mapping[str, Any]
    ) -> str:
        """Render one provider index.md from index.template.md or details."""
        uids = str(svc.get("uids") or svc.get("uid") or "")
        svc_uid = str(svc.get("uid") or "unknown")
        tpl_path = (
            self.catalog.rootDir()
            / "services"
            / uids
            / p_uid
            / "index.template.md"
        )
        diag_raw = str(provider.get("diagnostics") or "").strip()
        diag_heading = (
            f'{LT}h2 id="diagnostic-checks"{GT}'
            f"Diagnostic Checks ({svc_uid} {p_uid}){LT}/h2{GT}"
        )

        if tpl_path.is_file():
            tpl_text = platform.AtomicUtf8Io.readText(tpl_path)
            if not diag_raw:
                return tpl_text
            diag_block = f"{diag_heading}\n\n{diag_raw}\n\n"
            if "__DIAGNOSTICS__" in tpl_text:
                return tpl_text.replace("__DIAGNOSTICS__", diag_block)
            return tpl_text + "\n" + diag_block

        p_lines = [f"# {p_uid}: {provider.get('name', p_uid)}\n", "## Overview\n"]
        for paragraph in provider.get("details") or []:
            p_lines.append(textwrap.fill(str(paragraph), width=80))
            p_lines.append("")
        if diag_raw:
            p_lines.append(diag_heading)
            p_lines.append(diag_raw)
            p_lines.append("")
        return "\n".join(p_lines)

    def _writeServiceDocs(
        self, services: Mapping[str, Any], quiet: bool, state_dir: Path
    ) -> List[Path]:
        """Write service and provider index.md files under state/agent/."""
        written: List[Path] = []
        for svc in services.values():
            if not isinstance(svc, Mapping):
                continue
            uids = str(svc.get("uids") or svc.get("uid") or "")
            svc_lines = [f"# {svc.get('name', uids)} Overview\n", "## Providers\n"]
            providers = svc.get("providers") or {}
            for p_uid, provider in providers.items():
                if not isinstance(provider, Mapping):
                    continue
                svc_lines.append(f"### {provider.get('name', p_uid)}")
                overview = str(provider.get("overview") or "").strip()
                svc_lines.append(
                    (textwrap.fill(overview, width=80) + "\n")
                    if overview
                    else "\n"
                )
                prov_md = self._renderProviderMd(svc, str(p_uid), provider)
                prov_dest = state_dir / "services" / uids / str(p_uid) / "index.md"
                written.append(
                    self.catalog.saveFile(
                        prov_dest, prov_md, backup=False, quiet=quiet
                    )
                )
            svc_dest = state_dir / "services" / uids / "index.md"
            written.append(
                self.catalog.saveFile(
                    svc_dest, "\n".join(svc_lines), backup=False, quiet=quiet
                )
            )
        return written

    def compileCatalog(self, quiet: bool = False) -> List[Path]:
        """Generate PLANES, TIERS, SERVICES, and index files in state/agent/."""
        struct = self.catalog.loadStructure()
        planes = struct.get("planes") or {}
        tiers = struct.get("tiers") or {}
        services = struct.get("services") or {}
        state_dir = core.HostPaths.resolveAgentStateDir(
            self.catalog.rootDir(), environ=self.catalog.environ
        )
        written: List[Path] = []

        if isinstance(planes, Mapping) and planes:
            written.append(
                self.catalog.saveFile(
                    state_dir / "docs" / "PLANES.md",
                    self._buildPlanesMd(planes),
                    backup=False,
                    quiet=quiet,
                )
            )
        if isinstance(tiers, Mapping) and tiers:
            written.append(
                self.catalog.saveFile(
                    state_dir / "docs" / "TIERS.md",
                    self._buildTiersMd(tiers),
                    backup=False,
                    quiet=quiet,
                )
            )
        if isinstance(services, Mapping):
            written.append(
                self.catalog.saveFile(
                    state_dir / "docs" / "SERVICES.md",
                    self._buildServicesMd(services),
                    backup=False,
                    quiet=quiet,
                )
            )
            written.extend(
                self._writeServiceDocs(services, quiet=quiet, state_dir=state_dir)
            )
        return written
