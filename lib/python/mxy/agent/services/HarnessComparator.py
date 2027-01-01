"""Side-by-side multi-provider harness evaluator in isolated project clones."""

"""Side-by-side multi-provider harness evaluator in isolated project clones."""

import ast
import concurrent.futures
import datetime
import difflib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from mxy.agent import core  # HostPaths
from mxy.core import log, platform  # AtomicUtf8Io, ProgressColumn, TextTable

from .HarnessService import HarnessService

CmdRunner = Callable[
    [Sequence[str], Path, Mapping[str, str], float],
    subprocess.CompletedProcess[str],
]


class HarnessComparator:
    """Runs declarative eval cases across 2..N providers in cloned sandboxes."""

    DEFAULT_CONTENDERS: Tuple[str, str] = (
        "local_farm:medium-model",
        "agy@medium",
    )
    DEFAULT_CASE: str = "micro_banner"
    DEFAULT_TIMEOUT_SEC: float = 300.0
    IGNORE_NAMES: frozenset[str] = frozenset(
        {"__pycache__", ".DS_Store", "contract.py"}
    )
    IGNORE_SUFFIXES: Tuple[str, ...] = (".pyc", ".bak", ".tmp", "~")

    def __init__(
        self,
        harness_service: Optional[HarnessService] = None,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
        cmd_runner: Optional[CmdRunner] = None,
        python_exe: Optional[str] = None,
        now_fn: Optional[Callable[[], datetime.datetime]] = None,
        err_stream: Optional[Any] = None,
    ) -> None:
        """Bind HarnessService, workspace paths, and subprocess/clock seams."""
        self.service: HarnessService = harness_service or HarnessService(
            agent_root=agent_root, environ=environ
        )
        self.agent_root: Path = self.service.agent_root
        self.projects_root: Path = self.service.projects_root
        self.state_dir: Path = core.HostPaths.resolveAgentStateDir(
            self.agent_root, environ=self.service.environ
        )
        self._cmd_runner: CmdRunner = cmd_runner or self._defaultRun
        self.python_exe: str = str(python_exe or sys.executable)
        self._now_fn = now_fn or (
            lambda: datetime.datetime.now(datetime.timezone.utc)
        )
        self._err_stream: Optional[Any] = err_stream

    @staticmethod
    def _defaultRun(
        cmd: Sequence[str],
        cwd: Path,
        env: Mapping[str, str],
        timeout_sec: float,
    ) -> subprocess.CompletedProcess[str]:
        """Run subprocess with explicit environment and bounded timeout."""
        try:
            return subprocess.run(
                list(cmd),
                cwd=str(cwd),
                env=dict(env),
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(
                list(cmd), 124, "", f"Timed out after {timeout_sec}s"
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return subprocess.CompletedProcess(list(cmd), 127, "", str(exc))

    def evalsRoot(self, project: str = "canary") -> Path:
        """Return declarative eval corpus directory inside project/data/evals."""
        return self.projects_root / project / "data" / "evals"

    def listCases(self, project: str = "canary") -> List[Dict[str, Any]]:
        """Discover sorted declarative benchmark cases under data/evals."""
        root = self.evalsRoot(project)
        if not root.is_dir():
            return []
        cases: List[Dict[str, Any]] = []
        for case_file in sorted(root.glob("*/case.json")):
            loaded = platform.AtomicUtf8Io.readJson(case_file, default={})
            if not isinstance(loaded, dict):
                continue
            cid = str(loaded.get("id") or case_file.parent.name).strip()
            cases.append(
                {
                    "id": cid,
                    "tier": str(loaded.get("tier") or "batch"),
                    "project": str(loaded.get("project") or project),
                    "title": str(loaded.get("title") or cid),
                    "changed_files": list(loaded.get("changed_files") or ()),
                    "has_contract": (case_file.parent / "contract.py").is_file(),
                }
            )
        return cases

    def loadCase(
        self, case_id: str, project: str = "canary"
    ) -> Dict[str, Any]:
        """Load case.json, prompt.md, and optional held-out contract path."""
        clean_id = str(case_id or self.DEFAULT_CASE).strip()
        case_dir = self.evalsRoot(project) / clean_id
        meta_path = case_dir / "case.json"
        prompt_path = case_dir / "prompt.md"
        if not meta_path.is_file() or not prompt_path.is_file():
            raise ValueError(f"Eval case not found: {clean_id} ({case_dir})")
        meta = platform.AtomicUtf8Io.readJson(meta_path, default={})
        if not isinstance(meta, dict):
            raise ValueError(f"Invalid JSON object in {meta_path}")
        contract = case_dir / "contract.py"
        return {
            "id": str(meta.get("id") or clean_id),
            "title": str(meta.get("title") or clean_id),
            "tier": str(meta.get("tier") or "batch"),
            "project": str(meta.get("project") or project),
            "timeout_sec": float(
                meta.get("timeout_sec") or self.DEFAULT_TIMEOUT_SEC
            ),
            "changed_files": [
                str(p).strip()
                for p in (meta.get("changed_files") or ())
                if str(p).strip()
            ],
            "prompt": prompt_path.read_text(encoding="utf-8").strip(),
            "contract_path": contract if contract.is_file() else None,
        }

    @classmethod
    def parseContenderSpec(
        cls, raw_spec: str, index: int = 1
    ) -> Dict[str, Any]:
        """Parse [label=]provider[:model][@effort] into a contender config."""
        clean = str(raw_spec or "").strip()
        if not clean:
            raise ValueError("Contender specification must be non-empty.")
        explicit_lbl = ""
        body = clean
        if "=" in clean:
            explicit_lbl, body = clean.split("=", 1)
            explicit_lbl = explicit_lbl.strip()
            body = body.strip()
        effort: Optional[str] = None
        if "@" in body:
            body, raw_eff = body.rsplit("@", 1)
            effort = raw_eff.strip() or None
        model: Optional[str] = None
        if ":" in body:
            prov_raw, raw_mod = body.split(":", 1)
            provider = prov_raw.strip().lower()
            model = raw_mod.strip() or None
        else:
            provider = body.strip().lower()

        transport = "openai_http" if provider == "local_farm" else "print"
        mode = "auto" if provider == "agy" else None
        if provider == "local_farm" and not model:
            model = "complex-model"
        label = explicit_lbl or (
            f"{provider}:{model}"
            if model
            else (f"{provider}@{effort}" if effort else provider)
        )
        slug_base = re.sub(r"[^a-zA-Z0-9_.-]+", "_", label).strip("_")
        return {
            "label": label,
            "slug": f"{index:02d}_{slug_base or provider}",
            "provider": provider,
            "transport": transport,
            "model": model,
            "effort": effort,
            "mode": mode,
        }

    def _copyProjectTree(self, src_dir: Path, dst_dir: Path) -> None:
        """Copy project files into dst_dir while omitting held-out contracts."""
        for item in sorted(src_dir.rglob("*")):
            rel = item.relative_to(src_dir)
            if any(part in self.IGNORE_NAMES for part in rel.parts):
                continue
            if item.name.endswith(self.IGNORE_SUFFIXES):
                continue
            target = dst_dir / rel
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            elif item.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, target)

    def stageSandbox(
        self, sandbox_root: Path, project: str = "canary"
    ) -> Path:
        """Materialize isolated sandbox_root with core/.venv links and project copy."""
        src_proj = self.projects_root / project
        if not src_proj.is_dir():
            raise ValueError(f"Target project missing: {src_proj}")
        sandbox_root.mkdir(parents=True, exist_ok=True)
        for root_doc in (".Makefile.inherit", "AGENTS.md"):
            src_doc = self.projects_root / root_doc
            if src_doc.is_file():
                shutil.copy2(src_doc, sandbox_root / root_doc)
        for link_name in ("core", ".venv"):
            link_src = self.projects_root / link_name
            link_dst = sandbox_root / link_name
            if link_src.is_dir() and not link_dst.exists() and not link_dst.is_symlink():
                link_dst.symlink_to(link_src)
        clone_proj = sandbox_root / project
        clone_proj.mkdir(parents=True, exist_ok=True)
        self._copyProjectTree(src_proj, clone_proj)
        return clone_proj

    @staticmethod
    def _checkCloneAst(
        sandbox_root: Path, changed_files: Sequence[str]
    ) -> Dict[str, Any]:
        """Verify Python syntax, OO line caps, 1-line docstrings, and zero cwd."""
        errors: List[str] = []
        for rel in changed_files:
            target = sandbox_root / rel
            if not target.is_file():
                errors.append(f"missing expected file: {rel}")
                continue
            if not rel.endswith(".py"):
                continue
            src = target.read_text(encoding="utf-8")
            lines = src.splitlines()
            if len(lines) > 750:
                errors.append(f"{rel}: {len(lines)}L exceeds 750L cap")
            try:
                tree = ast.parse(src, filename=rel)
            except SyntaxError as exc:
                errors.append(f"{rel}: SyntaxError line {exc.lineno}")
                continue
            if target.name != "__init__.py" and not ast.get_docstring(tree):
                errors.append(f"{rel}: missing module docstring")
            for node in ast.walk(tree):
                if isinstance(
                    node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
                ):
                    span = (node.end_lineno or node.lineno) - node.lineno + 1
                    if not isinstance(node, ast.ClassDef) and span > 110:
                        errors.append(f"{rel}:{node.name} {span}L > 110L")
                    if not node.name.startswith("_") and not ast.get_docstring(
                        node
                    ):
                        errors.append(f"{rel}:{node.name} missing docstring")
                if isinstance(node, ast.Attribute) and node.attr in (
                    "cwd",
                    "getcwd",
                ):
                    errors.append(f"{rel}: forbidden {node.attr}() call")
        return {"ok": not errors, "errors": errors}

    def _computeDiffStats(
        self, clone_proj: Path, project: str
    ) -> Dict[str, Any]:
        """Compute changed file count and unified diff +/- lines vs baseline."""
        base_proj = self.projects_root / project
        rel_set: set[str] = set()
        for root in (base_proj, clone_proj):
            for p in root.rglob("*"):
                if not p.is_file():
                    continue
                rel = p.relative_to(root)
                if any(part in self.IGNORE_NAMES for part in rel.parts):
                    continue
                if p.name.endswith(self.IGNORE_SUFFIXES):
                    continue
                rel_set.add(rel.as_posix())
        changed: List[str] = []
        added = 0
        removed = 0
        for rel_str in sorted(rel_set):
            b_file = base_proj / rel_str
            c_file = clone_proj / rel_str
            b_lines = (
                b_file.read_text(encoding="utf-8", errors="replace").splitlines()
                if b_file.is_file()
                else []
            )
            c_lines = (
                c_file.read_text(encoding="utf-8", errors="replace").splitlines()
                if c_file.is_file()
                else []
            )
            if b_lines == c_lines:
                continue
            changed.append(rel_str)
            for dline in difflib.unified_diff(b_lines, c_lines, lineterm=""):
                if dline.startswith("+") and not dline.startswith("+++"):
                    added += 1
                elif dline.startswith("-") and not dline.startswith("---"):
                    removed += 1
        return {
            "files_changed": len(changed),
            "changed_paths": changed,
            "added_lines": added,
            "removed_lines": removed,
        }

    _HERMETIC_UNITTEST_SCRIPT: str = (
        "import importlib.util, pathlib, sys, unittest\n"
        "clone_proj = pathlib.Path(sys.argv[1]).resolve()\n"
        "core_lib = pathlib.Path(sys.argv[2]).resolve()\n"
        "clone_lib = (clone_proj / 'lib' / 'python').resolve()\n"
        "tests_root = (clone_proj / 'tests' / 'python').resolve()\n"
        "keep = []\n"
        "for item in sys.path:\n"
        "    if not item:\n"
        "        continue\n"
        "    try:\n"
        "        rp = pathlib.Path(item).resolve()\n"
        "    except OSError:\n"
        "        keep.append(item)\n"
        "        continue\n"
        "    if rp in (clone_lib, core_lib, tests_root) or (rp / 'mxy').is_dir():\n"
        "        continue\n"
        "    keep.append(item)\n"
        "sys.path[:] = [str(tests_root), str(clone_lib), str(core_lib), *keep]\n"
        "files = sorted(tests_root.rglob('Test*.py')) if tests_root.is_dir() else []\n"
        "if not files:\n"
        "    sys.exit(0)\n"
        "loader = unittest.TestLoader()\n"
        "suite = unittest.TestSuite()\n"
        "for idx, path_obj in enumerate(files):\n"
        "    name = f'_eval_t_{idx}_{path_obj.stem}'\n"
        "    spec = importlib.util.spec_from_file_location(name, path_obj)\n"
        "    if spec is None or spec.loader is None:\n"
        "        raise RuntimeError(f'Unable to load {path_obj}')\n"
        "    mod = importlib.util.module_from_spec(spec)\n"
        "    sys.modules[name] = mod\n"
        "    spec.loader.exec_module(mod)\n"
        "    suite.addTests(loader.loadTestsFromModule(mod))\n"
        "res = unittest.TextTestRunner(verbosity=1).run(suite)\n"
        "sys.exit(0 if (suite.countTestCases() > 0 and res.wasSuccessful()) else 1)\n"
    )

    _HERMETIC_CONTRACT_SCRIPT: str = (
        "import pathlib, runpy, sys\n"
        "clone_proj = pathlib.Path(sys.argv[1]).resolve()\n"
        "core_lib = pathlib.Path(sys.argv[2]).resolve()\n"
        "contract_py = pathlib.Path(sys.argv[3]).resolve()\n"
        "clone_lib = (clone_proj / 'lib' / 'python').resolve()\n"
        "keep = []\n"
        "for item in sys.path:\n"
        "    if not item:\n"
        "        continue\n"
        "    try:\n"
        "        rp = pathlib.Path(item).resolve()\n"
        "    except OSError:\n"
        "        keep.append(item)\n"
        "        continue\n"
        "    if rp in (clone_lib, core_lib) or (rp / 'mxy').is_dir():\n"
        "        continue\n"
        "    keep.append(item)\n"
        "sys.path[:] = [str(clone_lib), str(core_lib), *keep]\n"
        "sys.argv = [str(contract_py), str(clone_proj)]\n"
        "runpy.run_path(str(contract_py), run_name='__main__')\n"
    )

    def evaluateClone(
        self,
        sandbox_root: Path,
        case: Mapping[str, Any],
        timeout_sec: float = 60.0,
    ) -> Dict[str, Any]:
        """Grade one contender sandbox across AST, unit tests, and contract."""
        project = str(case["project"])
        clone_proj = sandbox_root / project
        ast_res = self._checkCloneAst(sandbox_root, case["changed_files"])
        core_lib = self.projects_root / "core" / "lib" / "python"
        py_path = f"{clone_proj / 'lib' / 'python'}:{core_lib}"
        env = {
            **os.environ,
            **dict(self.service.environ),
            "PYTHONPATH": py_path,
        }

        u_cmd = [
            self.python_exe,
            "-c",
            self._HERMETIC_UNITTEST_SCRIPT,
            str(clone_proj),
            str(core_lib),
        ]
        u_proc = self._cmd_runner(u_cmd, clone_proj, env, timeout_sec)
        unit_ok = u_proc.returncode == 0

        contract_path = case.get("contract_path")
        contract_ok = True
        contract_out = "skipped"
        if isinstance(contract_path, Path) and contract_path.is_file():
            c_cmd = [
                self.python_exe,
                "-c",
                self._HERMETIC_CONTRACT_SCRIPT,
                str(clone_proj),
                str(core_lib),
                str(contract_path),
            ]
            c_proc = self._cmd_runner(c_cmd, clone_proj, env, timeout_sec)
            contract_ok = c_proc.returncode == 0
            contract_out = (
                (c_proc.stdout or "") + "\n" + (c_proc.stderr or "")
            ).strip()[-400:]

        diff_stats = self._computeDiffStats(clone_proj, project)
        errors = list(ast_res["errors"])
        if not unit_ok:
            u_tail = ((u_proc.stdout or "") + "\n" + (u_proc.stderr or "")).strip()
            errors.append(f"unit tests failed: {u_tail[-240:]}")
        if not contract_ok:
            errors.append(f"held-out contract failed: {contract_out[-240:]}")
        return {
            "ok": ast_res["ok"] and unit_ok and contract_ok,
            "ast_ok": ast_res["ok"],
            "unit_ok": unit_ok,
            "contract_ok": contract_ok,
            "diff": diff_stats,
            "errors": errors,
        }

    @staticmethod
    def _extractTokens(parsed_json: Any) -> int:
        """Extract total token count across SDK, PrintDriver, and OpenAI JSON."""
        if not isinstance(parsed_json, Mapping):
            return 0
        usage = parsed_json.get("usage")
        if not isinstance(usage, Mapping):
            return 0
        for key in ("total_tokens", "total_token_count"):
            val = usage.get(key)
            if isinstance(val, (int, float)) and val > 0:
                return int(val)
        inp = int(usage.get("input_tokens") or usage.get("prompt_tokens") or 0)
        out = int(
            usage.get("output_tokens") or usage.get("completion_tokens") or 0
        )
        return inp + out

    def _runOneContender(
        self,
        spec: Mapping[str, Any],
        case: Mapping[str, Any],
        run_dir: Path,
        timeout_sec: float,
        stream: bool,
    ) -> Dict[str, Any]:
        """Stage clone, execute HarnessService.runTask, and score contender."""
        sandbox_root = run_dir / str(spec["slug"])
        clone_proj = self.stageSandbox(sandbox_root, project=str(case["project"]))
        req: Dict[str, Any] = {
            "provider": spec["provider"],
            "transport": spec["transport"],
            "prompt": case["prompt"],
            "cwd": str(clone_proj),
            "timeout_sec": timeout_sec,
            "stream": stream,
            "verify": False,
        }
        for opt_key in ("model", "effort", "mode"):
            if spec.get(opt_key):
                req[opt_key] = spec[opt_key]

        run_res = self.service.runTask(req)
        eval_res = self.evaluateClone(sandbox_root, case)
        overall_ok = bool(run_res.get("ok")) and bool(eval_res["ok"])
        err_list = []
        if run_res.get("error"):
            err_list.append(str(run_res["error"]))
        err_list.extend(eval_res["errors"])
        return {
            "label": spec["label"],
            "slug": spec["slug"],
            "provider": spec["provider"],
            "model": spec.get("model"),
            "effort": spec.get("effort"),
            "ok": overall_ok,
            "driver_ok": bool(run_res.get("ok")),
            "duration_ms": int(run_res.get("duration_ms") or 0),
            "tokens": self._extractTokens(run_res.get("parsed_json")),
            "clone_dir": str(clone_proj),
            "evaluation": eval_res,
            "error": "; ".join(err_list),
        }

    def _preflightContenders(
        self,
        specs: Sequence[Mapping[str, Any]],
        skip_missing: bool = False,
    ) -> Tuple[List[Dict[str, Any]], List[str], List[str]]:
        """Warn on non-READY contender providers and optionally filter them out."""
        list_fn = getattr(self.service, "listProviders", None)
        if not callable(list_fn):
            return [dict(s) for s in specs], [], []
        prov_map: Dict[str, Mapping[str, Any]] = {}
        for row in list_fn() or ():
            if isinstance(row, Mapping):
                pid = str(row.get("id") or "").strip().lower()
                if pid:
                    prov_map[pid] = row
        err_out = self._err_stream if self._err_stream is not None else sys.stderr
        kept: List[Dict[str, Any]] = []
        warnings: List[str] = []
        skipped: List[str] = []
        for sp in specs:
            pid = str(sp.get("provider") or "").strip().lower()
            row = prov_map.get(pid)
            if row is not None and not row.get("ready"):
                reason = str(row.get("reason") or "provider not ready").strip()
                msg = (
                    f"WARNING: contender '{sp['label']}' "
                    f"(provider={pid}) is MISS: {reason}"
                )
                warnings.append(msg)
                err_out.write(msg + "\n")
                if skip_missing:
                    skipped.append(str(sp["label"]))
                    continue
            kept.append(dict(sp))
        if skip_missing and not kept:
            raise ValueError(
                "No READY contenders remain after skipping MISS providers."
            )
        return kept, warnings, skipped

    def runComparison(
        self,
        case_id: str = DEFAULT_CASE,
        contenders: Optional[Sequence[str]] = None,
        timeout_sec: Optional[float] = None,
        parallel: bool = False,
        cleanup: bool = False,
        stream: bool = True,
        skip_missing: bool = False,
    ) -> Dict[str, Any]:
        """Run case_id across 2..N contenders, score clones, and log JSONL."""
        case = self.loadCase(case_id)
        raw_specs = list(contenders or self.DEFAULT_CONTENDERS)
        if len(raw_specs) < 2:
            raise ValueError("runcmp requires at least 2 contenders.")
        parsed_specs = [
            self.parseContenderSpec(s, idx + 1) for idx, s in enumerate(raw_specs)
        ]
        specs, warnings, skipped = self._preflightContenders(
            parsed_specs, skip_missing=skip_missing
        )
        stamp = self._now_fn().strftime("%Y%m%dT%H%M%SZ")
        run_id = f"{stamp}_{case['id']}"
        evals_state = self.state_dir / "evals"
        run_dir = evals_state / "runs" / run_id
        eff_timeout = float(timeout_sec or case["timeout_sec"])

        if parallel:
            with concurrent.futures.ThreadPoolExecutor(
                max_workers=len(specs)
            ) as pool:
                futs = [
                    pool.submit(
                        self._runOneContender,
                        sp,
                        case,
                        run_dir,
                        eff_timeout,
                        False,
                    )
                    for sp in specs
                ]
                results = [f.result() for f in futs]
        else:
            results = [
                self._runOneContender(sp, case, run_dir, eff_timeout, stream)
                for sp in specs
            ]

        ledger_path = evals_state / "history.jsonl"
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with ledger_path.open("a", encoding="utf-8") as fh:
            for item in results:
                rec = {
                    "recorded_at": stamp,
                    "run_id": run_id,
                    "case_id": case["id"],
                    "tier": case["tier"],
                    "label": item["label"],
                    "provider": item["provider"],
                    "ok": item["ok"],
                    "duration_ms": item["duration_ms"],
                    "tokens": item["tokens"],
                    "diff": item["evaluation"]["diff"],
                }
                fh.write(json.dumps(rec, sort_keys=True) + "\n")

        if cleanup and run_dir.is_dir():
            shutil.rmtree(run_dir, ignore_errors=True)

        return {
            "ok": all(r["ok"] for r in results),
            "run_id": run_id,
            "case_id": case["id"],
            "title": case["title"],
            "tier": case["tier"],
            "run_dir": str(run_dir),
            "cleaned_up": bool(cleanup),
            "ledger_path": str(ledger_path),
            "warnings": warnings,
            "skipped_contenders": skipped,
            "results": results,
        }

    @classmethod
    def formatComparisonTable(
        cls, results: Sequence[Mapping[str, Any]], max_width: int = 80
    ) -> str:
        """Render <= 80-column side-by-side contender comparison TextTable."""
        cols = [
            log.ProgressColumn("label", label="CONTENDER", width=24, align="left"),
            log.ProgressColumn("gate", label="GATE", width=4, align="left"),
            log.ProgressColumn("tests", label="U/C/A", width=7, align="left"),
            log.ProgressColumn("sec", label="SEC", width=7, align="right"),
            log.ProgressColumn("tok", label="TOKENS", width=8, align="right"),
            log.ProgressColumn("diff", label="DIFF", width=20, align="left"),
        ]
        rows: List[Dict[str, str]] = []
        for item in results:
            ev = item.get("evaluation") or {}
            diff = ev.get("diff") or {}
            u_flag = "P" if ev.get("unit_ok") else "F"
            c_flag = "P" if ev.get("contract_ok") else "F"
            a_flag = "P" if ev.get("ast_ok") else "F"
            sec_txt = f"{int(item.get('duration_ms') or 0) / 1000.0:.1f}s"
            tok_val = int(item.get("tokens") or 0)
            tok_txt = f"{tok_val:,}" if tok_val > 0 else "-"
            diff_txt = (
                f"{diff.get('files_changed', 0)}f "
                f"+{diff.get('added_lines', 0)}/-{diff.get('removed_lines', 0)}"
            )
            rows.append(
                {
                    "label": str(item.get("label") or ""),
                    "gate": "PASS" if item.get("ok") else "FAIL",
                    "tests": f"{u_flag}/{c_flag}/{a_flag}",
                    "sec": sec_txt,
                    "tok": tok_txt,
                    "diff": diff_txt,
                }
            )
        return log.TextTable(cols, sep="  ", max_width=max_width).render(rows)

    @classmethod
    def formatReportText(
        cls, report: Mapping[str, Any], max_width: int = 80
    ) -> str:
        """Format human-readable comparison header, table, and clone paths."""
        verdict = "OK" if report.get("ok") else "MIXED"
        results = list(report.get("results") or ())
        pass_n = sum(1 for r in results if r.get("ok"))
        lines = [
            f"[{verdict}] Harness Comparison: {report.get('case_id')} "
            f"({pass_n}/{len(results)} passed)",
            f"  ledger  : {report.get('ledger_path')}",
            f"  clones  : {'removed (--cleanup)' if report.get('cleaned_up') else report.get('run_dir')}",
            "",
            cls.formatComparisonTable(results, max_width=max_width),
        ]
        if not report.get("cleaned_up") and results:
            lines.append("")
            for item in results:
                lines.append(f"  {item['label']:<24} -> {item['clone_dir']}")
                if item.get("error"):
                    lines.append(f"    error: {str(item['error'])[:220]}")
        return "\n".join(lines)
