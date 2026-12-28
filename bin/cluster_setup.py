#!/usr/bin/env python3
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
import types as metaclaw

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _SCRIPT_DIR,
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core, taxonomy  # ClusterPlanner, HostPaths, SecretStore, ServiceCatalog
import sysprofile

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

def is_tailscale_active():
    """
    Checks if the Tailscale daemon is currently running on the host OS.
    """
    try:
        res = subprocess.run(['tailscale', 'status'], capture_output=True)
        return res.returncode == 0
    except Exception:
        return False

def get_local_tailscale_ip():
    """
    Queries the local Tailscale daemon directly for this machine's 100.x.y.z IP address,
    bypassing hostname matching entirely.
    """
    try:
        res = subprocess.run(['tailscale', 'status', '--json'], capture_output=True, text=True)
        if res.returncode == 0:
            data = json.loads(res.stdout)
            self_ips = data.get('Self', {}).get('TailscaleIPs', [])
            if self_ips:
                return self_ips[0]
    except Exception:
        pass
    return ""

def get_required_ssh_key():
    """Return deployment SSH key path if present, else None for Tailscale SSH."""
    home = os.path.expanduser("~")
    metaesque_key = os.path.join(home, ".ssh", "id_ed25519_metaesque")
    if os.path.exists(metaesque_key):
        return metaesque_key
    print(f"  [SSH] Key not found at {metaesque_key}; using default/Tailscale SSH.")
    return None

def run_remote(ip_address, ssh_user, key_filename, cmd, hide=False, prefix=""):
    """Execute a remote command over native OpenSSH with optional TTY stream."""
    ssh_cmd = [
        "ssh",
        "-o", "StrictHostKeyChecking=no",
        "-o", "UserKnownHostsFile=/dev/null",
        "-o", "LogLevel=ERROR",
    ]
    if key_filename:
        ssh_cmd.extend(["-i", key_filename])
    if not hide:
        ssh_cmd.append("-t")
    ssh_cmd.extend([f"{ssh_user}@{ip_address}", cmd])

    if hide:
        return subprocess.run(ssh_cmd, capture_output=True, text=True)
    if prefix:
        print(f"\n--- [Remote Stream: {prefix}] ---", flush=True)
    process = subprocess.run(ssh_cmd)
    if prefix:
        print(f"--- [End Stream: {prefix}] ---\n", flush=True)

    class _ExitResult:
        def __init__(self, returncode):
            self.returncode = returncode
            self.stderr = ""

    return _ExitResult(process.returncode)

def scp_remote(ip_address, ssh_user, key_filename, src, dst):
    """Transfer a file to a remote cluster node using native OpenSSH SCP."""
    scp_cmd = [
        "scp",
        "-o", "StrictHostKeyChecking=no",
        "-o", "UserKnownHostsFile=/dev/null",
        "-o", "LogLevel=ERROR",
    ]
    if key_filename:
        scp_cmd.extend(["-i", key_filename])
    scp_cmd.extend([str(src), f"{ssh_user}@{ip_address}:{dst}"])
    return subprocess.run(scp_cmd, capture_output=True, text=True)

def profile_remote_hardware(ip_address, ssh_user, key_filename):
    """
    Executes Phase 2 Interrogation via native SSH, bootstrapping the remote
    Python environment and invoking the remote sysprofile.py script.
    """
    try:
        print(f"  -> Connecting to {ssh_user}@{ip_address} via native SSH...")

        print("  -> Bootstrapping remote Python environment...")
        run_remote(ip_address, ssh_user, key_filename, "cd ~/repo && make -C bin install-code > /dev/null 2>&1", hide=True)

        print("  -> Syncing local sysprofile.py to remote node...")
        sysprofile_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sysprofile.py")
        scp_remote(ip_address, ssh_user, key_filename, sysprofile_path, "repo/bin/sysprofile.py")

        print("  -> Executing remote sysprofile.py...")
        # Use a python one-liner over SSH to import the remote sysprofile module and dump the dict
        cmd = """cd ~/repo && bin/.venv/bin/python -c "import sys; sys.path.insert(0, 'bin'); import sysprofile; import json; print(json.dumps(sysprofile.platform_details()))" """
        res = run_remote(ip_address, ssh_user, key_filename, cmd, hide=True)

        if res.returncode != 0:
            raise Exception(res.stderr.strip())

        hw_details = json.loads(res.stdout.strip())
        return hw_details

    except Exception as e:
        print(f"  -> FATAL: Remote interrogation failed: {e}")
        print("  -> Falling back to default baseline estimations.")
        return {
            "os": "Linux",
            "architecture": "x86_64",
            "ip_address": ip_address,
            "tailscale_active": True
        }

def get_tailscale_ip(target_hostname):
    """
    Executes 'tailscale status --json' and parses the output to dynamically
    find the Tailscale IP address associated with the requested hostname or alias.
    """
    try:
        res = subprocess.run(['tailscale', 'status', '--json'], capture_output=True, text=True, check=True)
        data = json.loads(res.stdout)

        target_clean = target_hostname.lower().split('.')[0]

        self_info = data.get('Self', {})
        self_host = self_info.get('HostName', '').lower().split('.')[0]
        self_dns = self_info.get('DNSName', '').lower().split('.')[0]
        if target_clean in [self_host, self_dns]:
            ips = self_info.get('TailscaleIPs', [])
            if ips:
                return ips[0]

        for peer_key, peer_info in data.get('Peer', {}).items():
            p_host = peer_info.get('HostName', '').lower().split('.')[0]
            p_dns = peer_info.get('DNSName', '').lower().split('.')[0]
            if target_clean in [p_host, p_dns]:
                ips = peer_info.get('TailscaleIPs', [])
                if ips:
                    return ips[0]

    except Exception:
        pass

    return ""

def _load_agent_core():
    """Bootstrap sys.path and return (agent_root, mxy.agent.core module)."""
    from pathlib import Path

    agent_root = Path(__file__).resolve().parent.parent
    for py_dir in (
        agent_root / "lib" / "python",
        agent_root.parent / "core" / "lib" / "python",
    ):
        if py_dir.is_dir() and str(py_dir) not in sys.path:
            sys.path.insert(0, str(py_dir))
    from mxy.agent import core  # HostPaths, SecretStore

    return core.HostPaths.inferAgentRoot(__file__), core

def configure_env_secrets(profile, ssh_key=None):
    """Persist cluster secrets in 0600 SecretStore and sync via env_instantiate."""
    import secrets
    import shlex
    import string

    print("\n[Phase 4] Configuring Global Secrets (0600 SecretStore)...")
    agent_root, core = _load_agent_core()
    store = core.SecretStore(agent_root=agent_root)

    litellm_dir = agent_root / "services" / "proxies" / "litellm"
    env_data = store.loadScope(litellm_dir, migrate_legacy=True, delete_legacy=True)
    active_key = env_data.get("ACTIVE_PROXY_KEY", "")
    gemini_key = env_data.get("GEMINI_API_KEY", "")

    if not active_key or "change_me" in str(active_key):
        alpha = string.ascii_letters + string.digits
        active_key = "sk-" + "".join(secrets.choice(alpha) for _ in range(32))
        print(f"  -> Generated new ACTIVE_PROXY_KEY: {active_key}")
    else:
        print("  -> ACTIVE_PROXY_KEY already exists. Preserving.")

    gem_in = input(f"  -> Enter GEMINI_API_KEY [{gemini_key or 'None'}]: ").strip()
    if gem_in:
        gemini_key = gem_in
    env_data["ACTIVE_PROXY_KEY"] = active_key
    env_data["GEMINI_API_KEY"] = gemini_key
    store.saveScope(litellm_dir, env_data, remove_legacy=True)

    ts_dir = agent_root / "services" / "networks" / "tailscale"
    ts_data = store.loadScope(ts_dir, migrate_legacy=True, delete_legacy=True)
    ts_key = ts_data.get("TAILSCALE_AUTHKEY", "")
    ts_in = input(f"  -> Enter TAILSCALE_AUTHKEY [{ts_key or 'None'}]: ").strip()
    if ts_in:
        ts_key = ts_in
    if ts_key:
        ts_data["TAILSCALE_AUTHKEY"] = ts_key
        store.saveScope(ts_dir, ts_data, remove_legacy=True)

    local_host = socket.gethostname()
    for node in profile.get("nodes", []):
        if node.get("hostname") == local_host or node.get("tier") not in (2, 4):
            continue
        ip = node["hardware"]["ip_address"]
        user = node.get("ssh_user") or os.environ.get("USER") or "metaclaw"
        print(f"  -> Pushing 0600 secrets to {node['hostname']} ({ip})...")
        proxy_cmd = (
            "python3 ~/repo/bin/env_instantiate.py "
            "--dir ~/repo/services/proxies/litellm "
            f"--set {shlex.quote('ACTIVE_PROXY_KEY=' + str(active_key))} "
            f"--set {shlex.quote('GEMINI_API_KEY=' + str(gemini_key))}"
        )
        res = run_remote(ip, user, ssh_key, proxy_cmd, hide=True)
        if res.returncode != 0:
            print(f"  -> WARNING: Failed to push Proxy secrets: {res.stderr}")
        if ts_key:
            ts_cmd = (
                "python3 ~/repo/bin/env_instantiate.py "
                "--dir ~/repo/services/networks/tailscale "
                f"--set {shlex.quote('TAILSCALE_AUTHKEY=' + str(ts_key))}"
            )
            res_ts = run_remote(ip, user, ssh_key, ts_cmd, hide=True)
            if res_ts.returncode != 0:
                print("  -> WARNING: Failed to push Tailscale secrets.")

def _prompt_cluster_routing(profile):
    """Prompt operator for cluster tier, routing strategy, and granularity."""
    print("\nConfigure Cluster Topology:")
    print("  [0] Tier 0: Single Laptop Minilith (Constrained Context)")
    print("  [1] Tier 1: Single Mini-PC Monolith (All-In-One Node)")
    print("  [2] Tier 2: Data Sovereignty Farm (Split Control + Compute Nodes)")
    while True:
        tier_choice = input("Select cluster architecture [0]: ").strip() or "0"
        if tier_choice in ("0", "1", "2"):
            break
        print("Invalid allocation tier choice.")

    print("\nSelect Prompt Routing Strategy for OpenClaw:")
    print("  [1] Lexical + Predictive (Uses local Judge Model)")
    print("  [2] Pass-Through (Rigid 1:1 YAML mapping)")
    print("  [3] Semantic-Predictive (Hybrid Vector + LLM Judge)")
    rmap = {"": "lexical_predictive", "1": "lexical_predictive", "2": "pass_through", "3": "semantic_predictive"}
    while True:
        r_choice = input("Enter choice [1]: ").strip()
        if r_choice in rmap:
            profile["routing_strategy"] = rmap[r_choice]
            break
        print("Invalid choice.")

    if profile["routing_strategy"] == "semantic_predictive":
        print("\nSelect Semantic Granularity: [1] Hierarchical  [2] Flat")
        while True:
            g_choice = input("Enter choice [1]: ").strip()
            if g_choice in ("", "1"):
                profile["semantic_granularity"] = "hierarchical"
                break
            if g_choice == "2":
                profile["semantic_granularity"] = "flat"
                break
            print("Invalid choice.")
    return tier_choice


def _collect_compute_nodes(profile, ssh_key):
    """Interrogate and append remote Tier 2 compute nodes into profile."""
    default_user = os.environ.get("USER") or "metaclaw"
    print("\nEnter remote Compute node network coordinates:")
    raw_hosts = input("Compute Node Hostname(s) [compute]: ").strip() or "compute"
    compute_hosts = [h.strip() for h in raw_hosts.split() if h.strip()]

    for compute_host in compute_hosts:
        print(f"\n--- Configuring Compute Node: {compute_host} ---")
        default_ip = get_tailscale_ip(compute_host)
        ip_lbl = f"  -> IP address [{default_ip}]: " if default_ip else "  -> IP address: "
        compute_ip = input(ip_lbl).strip() or default_ip
        ssh_user = input(f"  -> SSH Username [{default_user}]: ").strip() or default_user

        print(f"\n[Phase 2] Executing remote hardware interrogation on {compute_host}...")
        compute_hw = profile_remote_hardware(compute_ip, ssh_user, ssh_key)
        print(f"  Detected OS RAM: {compute_hw.get('ram_gb')} GB | GPU: {compute_hw.get('gpu_detected')}")
        compute_hw["ip_address"] = compute_ip

        c_hl = input(f"Is Compute node '{compute_host}' running headless? [y]: ").strip().lower()
        compute_hw["headless"] = False if c_hl in ("n", "no") else True
        profile["nodes"].append({
            "hostname": compute_host,
            "tier": 2,
            "planes": ["compute"],
            "require_wan": True,
            "ssh_user": ssh_user,
            "order_prefs": ["cost", "safety", "resources"],
            "hardware": compute_hw,
        })
    return compute_hosts


def _prompt_service_delegation(profile, compute_hosts):
    """Prompt workload-to-node delegation when multiple compute hosts exist."""
    if len(compute_hosts) <= 1:
        return
    print("\n[Compute Plane Delegation]")
    catalog = taxonomy.ServiceCatalog(agent_root=_AGENT_ROOT)
    compute_svcs = (
        catalog.loadStructure()
        .get("planes", {})
        .get("compute", {})
        .get("services", [])
    )
    routing = profile.get("service_routing", {})
    for svc in compute_svcs:
        print(f"\n  Available compute nodes: {', '.join(compute_hosts)}")
        while True:
            raw = input(f"  -> Node(s) for '{svc}' [{compute_hosts[0]}]: ").strip()
            picks = (raw or compute_hosts[0]).split()
            if all(t in compute_hosts for t in picks):
                routing[svc] = picks
                break
            print(f"     Invalid node(s). Choose from: {', '.join(compute_hosts)}")
    profile["service_routing"] = routing


def _broadcast_and_run_setup(agent_root, profile, profile_path, tier_choice, ssh_key):
    """Broadcast profile.json, sync 0600 secrets, and execute node_setup."""
    local_host = socket.gethostname()
    default_user = os.environ.get("USER") or "metaclaw"
    if tier_choice == "2":
        print("\n[Phase 3] Broadcasting unified profile.json to all cluster nodes...")
        for node in profile.get("nodes", []):
            if node["hostname"] != local_host:
                ip = node["hardware"]["ip_address"]
                user = node.get("ssh_user") or default_user
                res = scp_remote(ip, user, ssh_key, str(profile_path), "repo/profile.json")
                if res.returncode == 0:
                    print(f"  -> Successfully pushed to {node['hostname']}.")
                else:
                    print(f"  -> WARNING: Failed to push to {node['hostname']}: {res.stderr}")

    configure_env_secrets(profile, ssh_key)
    print("\n[Phase 5] Executing local and remote cluster setup tasks...")
    local_env = os.environ.copy()
    local_env["PYTHONPATH"] = str(agent_root)
    py_bin = agent_root / "bin" / ".venv" / "bin" / "python"
    py_exe = str(py_bin) if py_bin.is_file() else sys.executable
    subprocess.run([py_exe, str(agent_root / "bin" / "node_setup.py")], env=local_env)

    for node in profile.get("nodes", []):
        if node["hostname"] != local_host:
            ip = node["hardware"]["ip_address"]
            user = node.get("ssh_user") or default_user
            cmd = "cd ~/repo && PYTHONPATH=. bin/.venv/bin/python bin/node_setup.py && make setup-local"
            res = run_remote(ip, user, ssh_key, cmd, hide=False, prefix=node["hostname"])
            if res.returncode != 0:
                print(f"  -> WARNING: Remote setup failed on {node['hostname']}.")

def buildParser():
    """Build zero-CWD argument parser for interactive cluster setup."""
    import argparse

    return argparse.ArgumentParser(
        description=(
            "Profile Meta(Agent) cluster topology, broadcast profile.json, "
            "and configure isolated 0600 secrets."
        )
    )

def main(argv=None):
    """Profile cluster topology, broadcast profile.json, and configure secrets."""
    buildParser().parse_args(argv)
    print("==================================================")
    print(" MetaClaw Distributed Cluster Setup Engine")
    print("==================================================")
    agent_root, _core = _load_agent_core()
    local_host = socket.gethostname()
    local_hw = sysprofile.platform_details()
    ts_ip = get_local_tailscale_ip()
    if ts_ip:
        local_hw["ip_address"] = ts_ip
        local_hw["tailscale_active"] = True

    print(f"\n[Master] Profiling orchestrator node '{local_host}' ({local_hw['ip_address']})...")
    default_hl = "y" if local_hw.get("tailscale_active") else "n"
    hl_in = input(f"Is orchestrator node '{local_host}' running headless? [{default_hl}]: ").strip().lower()
    local_hw["headless"] = True if hl_in in ("y", "yes") else (False if hl_in in ("n", "no") else default_hl == "y")

    profile = {
        "cluster_id": "metaclaw-cluster-centralized",
        "routing_strategy": "lexical_predictive",
        "nodes": [],
    }
    tier_choice = _prompt_cluster_routing(profile)
    default_user = os.environ.get("USER") or "metaclaw"
    ssh_key = None

    if tier_choice == "2":
        profile["nodes"].append({
            "hostname": local_host,
            "tier": 2,
            "planes": ["control", "execution", "archive"],
            "require_wan": True,
            "ssh_user": default_user,
            "order_prefs": ["cost", "safety", "resources"],
            "hardware": local_hw,
        })
        ssh_key = get_required_ssh_key()
        compute_hosts = _collect_compute_nodes(profile, ssh_key)
        _prompt_service_delegation(profile, compute_hosts)
    else:
        profile["nodes"].append({
            "hostname": local_host,
            "tier": int(tier_choice),
            "planes": ["control", "compute", "execution", "archive"],
            "require_wan": False,
            "ssh_user": default_user,
            "order_prefs": ["cost", "safety", "resources"],
            "hardware": local_hw,
        })

    planner = taxonomy.ClusterPlanner(agent_root=agent_root)
    profile = planner.updateCluster(
        profile,
        local_host,
        int(tier_choice),
        profile["nodes"][0]["planes"],
        local_hw,
        tier_choice == "2",
        local_hw["headless"],
        ["cost", "safety", "resources"],
        profile.get("service_routing"),
    )
    profile_path = agent_root / "profile.json"
    profile_path.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
    print("\nSUCCESS: Idempotent profile.json compiled successfully.")
    _broadcast_and_run_setup(agent_root, profile, profile_path, tier_choice, ssh_key)
    print("\nCluster configuration complete. Proceed by running: make wizard-cluster")

if __name__ == "__main__":
    main()
