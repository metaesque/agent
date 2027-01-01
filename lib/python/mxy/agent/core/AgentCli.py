"""Zero-CWD Meta(Agent) CLI coordinator unifying diagnostics and subcommands."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, TextIO, Tuple

from .HostPaths import HostPaths
from .SecretStore import SecretStore

ScriptRunner = Callable[..., Any]


class AgentCli:
    """Orchestrates magent CLI subcommands without importlib or sys.argv drift."""

    SUBCOMMAND_SCRIPTS: Dict[str, Tuple[str, str]] = {
        "status": (
            "cluster_status.py",
            "Verify cluster Git SHA parity and optional service health.",
        ),
        "pull": (
            "pull_sync.py",
            "Fast-forward cluster Git worktrees, sync config, and check SHA parity.",
        ),
        "setup": (
            "cluster_setup.py",
            "Profile cluster hardware topology and configure 0600 secrets.",
        ),
        "orchestrate": (
            "orchestrate.py",
            "Reconcile local node service symlinks and .env.cluster DNS.",
        ),
        "symlinks": (
            "orchestrate.py",
            "Alias for orchestrate local service symlink reconciliation.",
        ),
        "env": (
            "env_instantiate.py",
            "Instantiate .env templates or migrate legacy secrets to SecretStore.",
        ),
        "todo": (
            "todo.py",
            "Display roadmap and validate service taxonomy metadata.",
        ),
        "conduits": (
            "audit_conduits.py",
            "Benchmark theoretical, negotiated, and actual farm cable and SSD speeds.",
        ),
    }

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
        stream: Optional[TextIO] = None,
        err_stream: Optional[TextIO] = None,
        script_runner: Optional[ScriptRunner] = None,
        python_exe: Optional[str] = None,
    ) -> None:
        """Bind agent root, environment, output streams, and subprocess seam."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else HostPaths.inferAgentRoot(environ=self.environ)
        )
        self._stream: Optional[TextIO] = stream
        self._err_stream: Optional[TextIO] = err_stream
        self._script_runner: ScriptRunner = script_runner or subprocess.run
        self._python_exe: str = python_exe or sys.executable

    def _out(self) -> TextIO:
        """Return bound stdout stream or current sys.stdout."""
        return self._stream if self._stream is not None else sys.stdout

    def _err(self) -> TextIO:
        """Return bound stderr stream or current sys.stderr."""
        return self._err_stream if self._err_stream is not None else sys.stderr

    def _writeOut(self, text: str) -> None:
        """Write one line to the active stdout stream."""
        self._out().write(f"{text}\n")

    def _writeErr(self, text: str) -> None:
        """Write one line to the active stderr stream."""
        self._err().write(f"{text}\n")

    @classmethod
    def buildParser(cls) -> argparse.ArgumentParser:
        """Build zero-CWD top-level argument parser for magent."""
        lines = [
            "Available subcommands:",
            "  doctor        Inspect zero-CWD HostPaths, secrets root, and node state.",
            "  secrets       Encrypt or restore mode 0600 SecretStore scopes via age.",
            "  topology      Reconcile compute runner delegation and routing in profile.json.",
            "  harness       Inspect and execute vendor-neutral CLI and local-farm drivers.",
            "  gui           Ensure SSH loopback tunnel and launch OpenClaw Control UI.",
        ]
        for sub_name, (_script, summary_txt) in cls.SUBCOMMAND_SCRIPTS.items():
            lines.append(f"  {sub_name:<12}  {summary_txt}")
        parser = argparse.ArgumentParser(
            prog="magent",
            description="Zero-CWD Meta(Agent) cluster and service orchestration CLI.",
            epilog="\n".join(lines),
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        parser.add_argument(
            "--agent-root",
            default=None,
            help="Optional explicit override for the Meta(Agent) project directory.",
        )
        parser.add_argument(
            "subcommand",
            nargs="?",
            default=None,
            metavar="SUBCOMMAND",
            help=(
                "Target subcommand (doctor, secrets, topology, harness, gui, "
                "conduits, status, pull, setup, orchestrate, env, todo)."
            ),
        )
        parser.add_argument(
            "args",
            nargs=argparse.REMAINDER,
            help="Trailing arguments forwarded to the selected subcommand.",
        )
        return parser

    def collectDoctorReport(self) -> Dict[str, Any]:
        """Build zero-CWD HostPaths and local readiness dictionary."""
        resolved = self.agent_root
        venv_py = resolved / "bin" / ".venv" / "bin" / "python"
        prof_path = HostPaths.resolveProfilePath(resolved, environ=self.environ)
        checks = {
            "project_json": (resolved / "project.json").is_file(),
            "planes_json": (resolved / ".planes.json").is_file(),
            "tiers_json": (resolved / ".tiers.json").is_file(),
            "services_dir": (resolved / "services").is_dir(),
        }
        return {
            "ok": all(checks.values()),
            "agent_root": str(resolved),
            "projects_root": str(HostPaths.resolveProjectsDir(resolved, environ=self.environ)),
            "parent_dir": str(HostPaths.resolveParentDir(resolved, environ=self.environ)),
            "workspace_dir": str(HostPaths.resolveWorkspace(resolved, environ=self.environ)),
            "config_dir": str(HostPaths.resolveConfigDir(resolved, environ=self.environ)),
            "external_dir": str(HostPaths.resolveExternalDir(resolved, environ=self.environ)),
            "secrets_dir": str(HostPaths.resolveSecretsDir(environ=self.environ)),
            "state_dir": str(HostPaths.resolveStateDir(resolved, environ=self.environ)),
            "agent_state_dir": str(HostPaths.resolveAgentStateDir(resolved, environ=self.environ)),
            "profile_path": str(prof_path),
            "nested_in_projects": HostPaths.isNestedInProjects(resolved),
            "profile_present": prof_path.is_file(),
            "venv_present": venv_py.is_file(),
            "checks": checks,
        }

    def runDoctor(self, argv: Sequence[str]) -> int:
        """Execute magent doctor diagnostics and emit human or JSON output."""
        doc_parser = argparse.ArgumentParser(
            prog="magent doctor",
            description="Inspect resolved zero-CWD Meta(Agent) paths and readiness.",
        )
        doc_parser.add_argument(
            "--json",
            action="store_true",
            help="Emit machine-readable JSON diagnostics.",
        )
        parsed = doc_parser.parse_args(list(argv))
        report = self.collectDoctorReport()
        if parsed.json:
            self._writeOut(json.dumps(report, indent=2))
            return 0 if report["ok"] else 1
        verdict = "OK" if report["ok"] else "FAIL"
        self._writeOut(f"[{verdict}] Meta(Agent) zero-CWD environment diagnostics")
        for key in (
            "agent_root", "projects_root", "parent_dir", "workspace_dir",
            "config_dir", "external_dir", "secrets_dir", "state_dir",
            "agent_state_dir", "profile_path", "nested_in_projects",
            "profile_present", "venv_present",
        ):
            self._writeOut(f"  {key:<19} : {report[key]}")
        return 0 if report["ok"] else 1

    @classmethod
    def buildSecretsParser(cls) -> argparse.ArgumentParser:
        """Build argument parser for magent secrets backup and restore."""
        sec_parser = argparse.ArgumentParser(
            prog="magent secrets",
            description="Backup or restore mode 0600 SecretStore scopes via age.",
        )
        sub = sec_parser.add_subparsers(dest="action", required=True)
        b_cmd = sub.add_parser(
            "backup",
            help="Encrypt mode 0600 secret scopes into METACLAW_CONFIG/secrets.age.",
        )
        b_cmd.add_argument("-r", "--recipient", default=None, help="Explicit age recipient key.")
        b_cmd.add_argument("-R", "--recipients-file", default=None, help="Age recipients file.")
        b_cmd.add_argument("-o", "--archive", default=None, help="Override secrets.age path.")
        b_cmd.add_argument("--json", action="store_true", help="Emit JSON backup summary.")

        r_cmd = sub.add_parser(
            "restore",
            help="Decrypt secrets.age back into mode 0600 SecretStore scopes.",
        )
        r_cmd.add_argument("-i", "--identity", default=None, help="Path to age private key.")
        r_cmd.add_argument("-a", "--archive", default=None, help="Override source secrets.age.")
        r_cmd.add_argument("--no-overwrite", action="store_true", help="Keep existing scopes.")
        r_cmd.add_argument("--json", action="store_true", help="Emit JSON restore summary.")
        return sec_parser

    def runSecrets(self, argv: Sequence[str]) -> int:
        """Execute age-encrypted SecretStore backup or restore subcommands."""
        sec_parser = self.buildSecretsParser()
        if not argv or argv[0] in ("-h", "--help"):
            sec_parser.print_help(file=self._out())
            return 0
        parsed = sec_parser.parse_args(list(argv))
        store = SecretStore(agent_root=self.agent_root, environ=self.environ)
        try:
            if parsed.action == "backup":
                res = store.backupArchive(
                    recipient=parsed.recipient,
                    recipients_file=parsed.recipients_file,
                    archive_path=parsed.archive,
                )
                verb = "Backed up"
            else:
                res = store.restoreArchive(
                    identity_file=parsed.identity,
                    archive_path=parsed.archive,
                    overwrite=(not bool(parsed.no_overwrite)),
                )
                verb = "Restored"
        except (FileNotFoundError, ValueError, RuntimeError) as exc:
            self._writeErr(f"FATAL: {exc}")
            return 1

        if parsed.json:
            self._writeOut(json.dumps(res, indent=2))
        else:
            self._writeOut(
                f"[OK] {verb} {res['count']} SecretStore scope(s) ({res['archive_path']})."
            )
        return 0

    @classmethod
    def buildTopologyParser(cls) -> argparse.ArgumentParser:
        """Build argument parser for non-interactive profile reconciliation."""
        top_parser = argparse.ArgumentParser(
            prog="magent topology",
            description="Reconcile compute runner hosts and OpenClaw routing strategy.",
        )
        top_parser.add_argument("--runners", default=None, help="Comma-separated runner hosts.")
        top_parser.add_argument(
            "--routing-strategy",
            choices=["pass_through", "lexical_predictive", "semantic_predictive"],
            default=None,
            help="Update OpenClaw gateway prompt routing strategy in profile.json.",
        )
        top_parser.add_argument(
            "--granularity",
            choices=["flat", "hierarchical"],
            default=None,
            help="Optional semantic routing granularity.",
        )
        top_parser.add_argument("--profile", default=None, help="Explicit profile.json path.")
        top_parser.add_argument("--json", action="store_true", help="Emit JSON summary.")
        return top_parser

    def runTopology(self, argv: Sequence[str]) -> int:
        """Update profile.json runner routing and recompute node providers."""
        from mxy.agent import taxonomy  # ClusterPlanner

        top_parser = self.buildTopologyParser()
        if argv and argv[0] in ("-h", "--help"):
            top_parser.print_help(file=self._out())
            return 0
        parsed = top_parser.parse_args(list(argv))
        prof_path = HostPaths.resolveProfilePath(
            self.agent_root, profile_path=parsed.profile, environ=self.environ
        )
        if not prof_path.is_file():
            self._writeErr(f"FATAL: profile.json not found at {prof_path}.")
            return 1

        profile = json.loads(prof_path.read_text(encoding="utf-8"))
        known_hosts = {str(n.get("hostname") or "") for n in profile.get("nodes") or []}
        routing_patch: Optional[Dict[str, Any]] = None
        if parsed.runners is not None:
            picks = [
                h.strip()
                for h in str(parsed.runners).replace(" ", ",").split(",")
                if h.strip()
            ]
            unknown = [h for h in picks if h not in known_hosts]
            if not picks or unknown:
                self._writeErr(
                    f"FATAL: Invalid runner host(s) {unknown or picks}; "
                    f"known nodes: {sorted(known_hosts)}."
                )
                return 1
            routing_patch = {"runner": picks}

        planner = taxonomy.ClusterPlanner(agent_root=self.agent_root, environ=self.environ)
        updated = planner.reconcileProfile(
            profile,
            routing_strategy=parsed.routing_strategy,
            semantic_granularity=parsed.granularity,
            service_routing=routing_patch,
        )
        dest = (
            prof_path
            if parsed.profile
            else (HostPaths.resolveAgentStateDir(self.agent_root, environ=self.environ) / "profile.json")
        )
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(updated, indent=2) + "\n", encoding="utf-8")
        summary = {
            "ok": True,
            "profile_path": str(dest),
            "routing_strategy": updated.get("routing_strategy", "lexical_predictive"),
            "service_routing": updated.get("service_routing") or {},
            "nodes": {
                str(n.get("hostname")): (n.get("providers") or {}).get("runner")
                for n in updated.get("nodes") or []
            },
        }
        if parsed.json:
            self._writeOut(json.dumps(summary, indent=2))
        else:
            self._writeOut(f"[OK] Reconciled cluster topology in {dest}")
            self._writeOut(f"  routing_strategy : {summary['routing_strategy']}")
            for host, r_spec in summary["nodes"].items():
                self._writeOut(f"  {host:<16} : runner={r_spec}")
        return 0

    @classmethod
    def buildHarnessParser(cls) -> argparse.ArgumentParser:
        """Build argument parser for magent harness doctor, list, run, and runcmp."""
        hp = argparse.ArgumentParser(
            prog="magent harness",
            description="Inspect providers and run or compare execution harness tasks.",
        )
        sub = hp.add_subparsers(dest="action", required=True)
        d_cmd = sub.add_parser("doctor", help="Inspect CLI and local-farm readiness.")
        d_cmd.add_argument("--json", action="store_true", help="Emit JSON diagnostics.")
        l_cmd = sub.add_parser("list", help="List available providers and transports.")
        l_cmd.add_argument("--json", action="store_true", help="Emit JSON provider rows.")

        r_cmd = sub.add_parser("run", help="Execute one bounded harness task.")
        r_cmd.add_argument("--spec-file", default=None, help="JSON task spec path.")
        r_cmd.add_argument("--prompt-file", default=None, help="UTF-8 prompt path or '-'.")
        r_cmd.add_argument("--provider", default=None, help="Target provider id.")
        r_cmd.add_argument("--transport", default=None, help="Transport (acp, print, openai_http).")
        r_cmd.add_argument("--prompt", default=None, help="Task prompt text.")
        r_cmd.add_argument("--model", default=None, help="Optional model override.")
        r_cmd.add_argument("--effort", default=None, help="Optional effort override.")
        r_cmd.add_argument("--mode", default=None, help="Optional mode override.")
        r_cmd.add_argument("--cwd", default=None, help="Optional working directory.")
        r_cmd.add_argument("--add-dir", action="append", default=[], help="Extra allowed directory.")
        r_cmd.add_argument("--sandbox", action="store_true", help="Enable CLI sandbox flag.")
        r_cmd.add_argument("-q", "--quiet", action="store_true", help="Suppress stderr progress.")
        r_cmd.add_argument("--timeout", type=float, default=None, help="Timeout in seconds.")
        r_cmd.add_argument("--verify", action="store_true", help="Run PostRunVerifier after success.")
        r_cmd.add_argument("--changed-file", action="append", default=[], help="File to verify.")
        r_cmd.add_argument("--json", action="store_true", help="Emit JSON result payload.")

        c_cmd = sub.add_parser(
            "runcmp",
            aliases=["compare"],
            help="Compare 2..N providers side-by-side in isolated canary clones.",
        )
        c_cmd.add_argument("--case", default="micro_banner", help="Eval case id.")
        c_cmd.add_argument("-c", "--contender", action="append", default=[], help="Contender spec.")
        c_cmd.add_argument("--list-cases", action="store_true", help="List available eval cases.")
        c_cmd.add_argument("--parallel", action="store_true", help="Run contenders concurrently.")
        c_cmd.add_argument("--cleanup", action="store_true", help="Remove clones after scoring.")
        c_cmd.add_argument("--timeout", type=float, default=None, help="Per-contender timeout.")
        c_cmd.add_argument("-q", "--quiet", action="store_true", help="Suppress progress lines.")
        c_cmd.add_argument("--json", action="store_true", help="Emit JSON comparison report.")
        return hp

    def _runHarnessCompare(self, svc: Any, parsed: argparse.Namespace) -> int:
        """Execute magent harness runcmp/compare verb via HarnessComparator."""
        from mxy.agent import services  # HarnessComparator

        comp = services.HarnessComparator(harness_service=svc)
        if parsed.list_cases:
            cases = comp.listCases()
            if parsed.json:
                self._writeOut(json.dumps(cases, indent=2))
            else:
                for c_row in cases:
                    self._writeOut(
                        f"{c_row['id']:<16} tier={c_row['tier']:<6} "
                        f"files={len(c_row['changed_files']):<2}  {c_row['title']}"
                    )
            return 0
        try:
            cmp_rep = comp.runComparison(
                case_id=parsed.case,
                contenders=list(parsed.contender) or None,
                timeout_sec=parsed.timeout,
                parallel=bool(parsed.parallel),
                cleanup=bool(parsed.cleanup),
                stream=not bool(parsed.quiet),
            )
        except (OSError, ValueError) as exc:
            self._writeErr(f"FATAL: {exc}")
            return 2
        if parsed.json:
            self._writeOut(json.dumps(cmp_rep, indent=2))
        else:
            self._writeOut(comp.formatReportText(cmp_rep, max_width=80))
        return 0 if cmp_rep.get("ok") else 1

    def _runHarnessTask(self, svc: Any, parsed: argparse.Namespace) -> int:
        """Execute magent harness run verb via HarnessService."""
        cli_args = {
            "spec_file": parsed.spec_file,
            "prompt_file": parsed.prompt_file,
            "provider": parsed.provider,
            "transport": parsed.transport,
            "prompt": parsed.prompt,
            "model": parsed.model,
            "effort": parsed.effort,
            "mode": parsed.mode,
            "cwd": parsed.cwd,
            "add_dirs": list(parsed.add_dir or ()),
            "sandbox": bool(parsed.sandbox),
            "stream": not bool(parsed.quiet),
            "timeout_sec": parsed.timeout,
            "verify": bool(parsed.verify),
            "changed_files": list(parsed.changed_file or ()),
        }
        try:
            req = svc.resolveTaskRequest(cli_args)
            res = svc.runTask(req)
        except (OSError, ValueError) as exc:
            self._writeErr(f"FATAL: {exc}")
            return 2
        if parsed.json:
            self._writeOut(json.dumps(res, indent=2))
        elif res.get("ok"):
            self._writeOut(str(res.get("output") or ""))
        else:
            self._writeErr(f"ERROR: {res.get('error') or 'harness task failed'}")
        return 0 if res.get("ok") else 1

    def runHarness(self, argv: Sequence[str]) -> int:
        """Execute magent harness doctor, list, run, or runcmp subcommands."""
        from mxy.agent import services  # HarnessService

        hp = self.buildHarnessParser()
        if not argv or argv[0] in ("-h", "--help"):
            hp.print_help(file=self._out())
            return 0
        parsed = hp.parse_args(list(argv))
        svc = services.HarnessService(agent_root=self.agent_root)
        if parsed.action == "doctor":
            report = svc.doctor()
            text = (
                json.dumps(report, indent=2)
                if parsed.json
                else svc.formatDoctorText(report, max_width=80)
            )
            self._writeOut(text)
            return 0 if report.get("ok") else 1
        if parsed.action == "list":
            rows = svc.listProviders()
            text = (
                json.dumps(rows, indent=2)
                if parsed.json
                else svc.formatProvidersTable(rows, max_width=80)
            )
            self._writeOut(text)
            return 0
        if parsed.action in ("runcmp", "compare"):
            return self._runHarnessCompare(svc, parsed)
        return self._runHarnessTask(svc, parsed)

    @classmethod
    def buildGuiParser(cls) -> argparse.ArgumentParser:
        """Build argument parser for one-command SSH-tunneled OpenClaw UI launch."""
        gp = argparse.ArgumentParser(
            prog="magent gui",
            description="Open an SSH tunnel to control (if remote) and launch OpenClaw UI.",
        )
        gp.add_argument("--host", default=None, help="Control node Tailscale IP or host.")
        gp.add_argument("--user", default="metaclaw", help="Remote SSH user on control.")
        gp.add_argument("--port", type=int, default=18789, help="Gateway loopback port.")
        gp.add_argument("--no-open", action="store_true", help="Print URL without browser.")
        gp.add_argument("--json", action="store_true", help="Emit JSON status output.")
        return gp

    def _resolveGuiHost(self, explicit_host: Optional[str]) -> Tuple[str, bool]:
        """Resolve (control_ip, is_local_control) from flag, profile, or cluster env."""
        import socket

        if explicit_host:
            clean = explicit_host.strip()
            return clean, clean in ("127.0.0.1", "localhost")
        local_short = socket.gethostname().split(".", 1)[0].lower()
        prof_p = HostPaths.resolveProfilePath(self.agent_root, environ=self.environ)
        if prof_p.is_file():
            try:
                nodes = (json.loads(prof_p.read_text(encoding="utf-8")).get("nodes") or [])
                ctrl = next((n for n in nodes if "control" in (n.get("planes") or [])), None)
                if isinstance(ctrl, Mapping):
                    c_host = str(ctrl.get("hostname") or "").split(".", 1)[0].lower()
                    c_ip = str((ctrl.get("hardware") or {}).get("ip_address") or "").strip()
                    if c_host and c_host == local_short:
                        return "127.0.0.1", True
                    if c_ip and c_ip not in ("127.0.0.1", "0.0.0.0"):
                        return c_ip, False
            except (OSError, ValueError):
                pass
        dns_p = HostPaths.resolveAgentStateDir(self.agent_root, environ=self.environ) / ".env.cluster"
        if dns_p.is_file():
            for ln in dns_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                if ln.startswith(("ACTIVE_GATEWAY_HOST=", "ACTIVE_PROXY_HOST=")):
                    val = ln.split("=", 1)[1].strip().strip("\"'")
                    if val and val not in ("127.0.0.1", "localhost"):
                        return val, False
        return "100.123.133.121", local_short == "control"

    @staticmethod
    def _isLoopbackOpen(port: int) -> bool:
        """Return True when 127.0.0.1:port accepts a TCP connection."""
        import socket

        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.4):
                return True
        except OSError:
            return False

    def runGui(self, argv: Sequence[str]) -> int:
        """Ensure SSH tunnel when remote, resolve gateway token, and open browser."""
        import webbrowser
        from .ClusterRepoPlan import ClusterRepoPlan

        gp = self.buildGuiParser()
        if argv and argv[0] in ("-h", "--help"):
            gp.print_help(file=self._out())
            return 0
        parsed = gp.parse_args(list(argv))
        port = int(parsed.port)
        host_ip, is_local = self._resolveGuiHost(parsed.host)
        tunneled = False
        if is_local:
            gw_dir = self.agent_root / "services" / "gateways" / "openclaw"
            tok = str(
                SecretStore(agent_root=self.agent_root, environ=self.environ)
                .loadScope(gw_dir)
                .get("OPENCLAW_GATEWAY_TOKEN")
                or ""
            ).strip()
        else:
            py_snip = (
                "python3 -c 'from pathlib import Path; import sys; "
                'r=Path.home()/"workspace/src/projects"; '
                'sys.path[:0]=[str(r/"agent/lib/python"),str(r/"core/lib/python")]; '
                'from mxy.agent import core; a=r/"agent"; '
                's=core.SecretStore(a).loadScope(a/"services/gateways/openclaw"); '
                'print(s.get("OPENCLAW_GATEWAY_TOKEN",""))'
                "'"
            )
            ssh_base = ClusterRepoPlan.sshBaseCmd(parsed.user, host_ip)
            t_res = self._script_runner(
                [*ssh_base, py_snip], capture_output=True, text=True, check=False
            )
            tok = (t_res.stdout or "").strip()
            if t_res.returncode != 0 or not tok:
                self._writeErr(f"FATAL: Unable to read gateway token from {host_ip}.")
                return 1
            if not self._isLoopbackOpen(port):
                tun_cmd = [
                    "ssh", "-fN", "-o", "ExitOnForwardFailure=yes",
                    *ClusterRepoPlan.SSH_OPTS,
                    "-L", f"{port}:127.0.0.1:{port}",
                    f"{parsed.user}@{host_ip}",
                ]
                f_res = self._script_runner(
                    tun_cmd, capture_output=True, text=True, check=False
                )
                if f_res.returncode != 0:
                    self._writeErr(f"FATAL: SSH tunnel to {host_ip}:{port} failed.")
                    return 1
            tunneled = True
        if not tok:
            self._writeErr("FATAL: OPENCLAW_GATEWAY_TOKEN is empty.")
            return 1
        url = f"http://127.0.0.1:{port}/#token={tok}"
        opened = False if parsed.no_open else bool(webbrowser.open(url))
        if parsed.json:
            self._writeOut(
                json.dumps(
                    {"ok": True, "host": host_ip, "port": port, "tunneled": tunneled, "opened": opened, "url": url},
                    indent=2,
                )
            )
        else:
            self._writeOut(f"[OK] OpenClaw Control UI ({host_ip} -> 127.0.0.1:{port})")
            self._writeOut(f"  url : {url}")
        return 0

    def dispatchScript(
        self, subcommand: str, forwarded: Sequence[str]
    ) -> int:
        """Execute a sibling agent/bin script via subprocess without sys.argv drift."""
        script_rel, _desc = self.SUBCOMMAND_SCRIPTS[subcommand]
        script_path = (self.agent_root / "bin" / script_rel).resolve()
        if not script_path.is_file():
            self._writeErr(f"[ERROR] Missing CLI target: {script_path}")
            return 1
        cmd = [self._python_exe, str(script_path), *list(forwarded)]
        res = self._script_runner(cmd, check=False)
        rc = getattr(res, "returncode", res)
        return int(rc) if isinstance(rc, int) else 0

    @staticmethod
    def _extractRootOverride(
        raw_args: Sequence[str],
    ) -> Tuple[Optional[str], List[str]]:
        """Strip leading --agent-root override before subcommand dispatch."""
        override: Optional[str] = None
        cleaned: List[str] = []
        idx = 0
        items = list(raw_args)
        while idx < len(items):
            tok = items[idx]
            if tok == "--agent-root" and idx + 1 < len(items):
                override = items[idx + 1]
                idx += 2
                continue
            if tok.startswith("--agent-root="):
                override = tok.split("=", 1)[1]
                idx += 1
                continue
            cleaned.extend(items[idx:])
            break
        return override, cleaned

    def run(self, argv: Optional[Sequence[str]] = None) -> int:
        """Parse argv, dispatch requested magent subcommand, and return exit code."""
        raw = list(argv) if argv is not None else sys.argv[1:]
        root_override, rest = self._extractRootOverride(raw)
        if not rest or rest[0] in ("-h", "--help"):
            self.buildParser().print_help(file=self._out())
            return 0
        cli = (
            AgentCli(
                agent_root=root_override,
                environ=self.environ,
                stream=self._stream,
                err_stream=self._err_stream,
                script_runner=self._script_runner,
                python_exe=self._python_exe,
            )
            if root_override
            else self
        )
        subcommand = rest[0]
        forwarded = rest[1:]
        if forwarded and forwarded[0] == "--":
            forwarded = forwarded[1:]
        if subcommand == "doctor":
            return cli.runDoctor(forwarded)
        if subcommand == "secrets":
            return cli.runSecrets(forwarded)
        if subcommand == "topology":
            return cli.runTopology(forwarded)
        if subcommand == "harness":
            return cli.runHarness(forwarded)
        if subcommand == "gui":
            return cli.runGui(forwarded)
        if subcommand in self.SUBCOMMAND_SCRIPTS:
            return cli.dispatchScript(subcommand, forwarded)
        self._writeErr(
            f"[ERROR] Unknown magent subcommand: {subcommand}. "
            "Run magent --help for usage."
        )
        return 2
