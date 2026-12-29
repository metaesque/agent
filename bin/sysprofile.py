import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys
import uuid

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core, taxonomy  # ClusterPlanner, HostPaths

def _get_ip_address():
  """Retrieves the primary LAN IP address for cross-node communication."""
  try:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(("8.8.8.8", 80))
    ip = s.getsockname()[0]
    s.close()
    return ip
  except Exception:
    return "127.0.0.1"

def _run_cmd(cmd):
  try:
    result = subprocess.run(
      cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
      text=True, check=True
    )
    return result.stdout.strip()
  except (subprocess.CalledProcessError, FileNotFoundError):
    return None

def _get_mac_gpu():
  output = _run_cmd(['system_profiler', 'SPDisplaysDataType', '-json'])
  if not output:
    return "Unknown Mac GPU", 0
  try:
    data = json.loads(output)
    cards = data.get('SPDisplaysDataType', [])
    if cards:
      card = cards[0]
      name = card.get('sppci_model', 'Apple Silicon')
      return name, 0
  except json.JSONDecodeError:
    pass
  return "Unknown Mac GPU", 0

def _get_linux_gpu(ram_bytes=0):
  # Check NVIDIA
  nvidia = _run_cmd([
    'nvidia-smi', '--query-gpu=name,memory.total', '--format=csv,noheader'
  ])
  if nvidia:
    first_line = nvidia.strip().split('\n')[0]
    parts = first_line.split(',')
    name = parts[0].strip()
    vram_str = parts[1].replace('MiB', '').strip() if len(parts) > 1 else "0"
    try:
        vram_mb = int(vram_str)
    except ValueError:
        vram_mb = 0
    return name, vram_mb * 1024 * 1024

  # Check AMD ROCm for dynamic VRAM mapping
  try:
    vram_json = _run_cmd(['rocm-smi', '--showmeminfo', 'vram', '--json'])
    if vram_json:
      data = json.loads(vram_json)
      total_vram_bytes = 0
      for card_key, card_info in data.items():
        if isinstance(card_info, dict) and 'VRAM Total Memory (B)' in card_info:
            total_vram_bytes += int(card_info['VRAM Total Memory (B)'])
      if total_vram_bytes > 0:
        # Check if it's an APU specifically to identify unified architecture
        cpu_info = _run_cmd(['cat', '/proc/cpuinfo'])
        if cpu_info and 'ryzen ai max' in cpu_info.lower():
            return "AMD Ryzen AI Max+ APU (Strix Halo)", total_vram_bytes
        return "AMD Radeon GPU (ROCm)", total_vram_bytes
  except Exception:
    pass

  # Fallback for undetected APUs
  cpu_info = _run_cmd(['cat', '/proc/cpuinfo'])
  if cpu_info and 'ryzen ai max' in cpu_info.lower():
    vram_bytes = int(ram_bytes * 3.0)
    return "AMD Ryzen AI Max+ APU (Strix Halo)", vram_bytes

  return "No Discrete GPU Detected", 0

def _is_tailscale_running():
  """Checks if the Tailscale daemon is currently running on the host OS."""
  try:
    result = subprocess.run(['tailscale', 'status'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return result.returncode == 0
  except FileNotFoundError:
    return False

def _get_hardware_ram_linux():
  """
  Extracts total physical hardware RAM dynamically, bypassing UMA OS-level hiding.
  """
  # Method 1: Use dmidecode to read the physical SPD DIMMs directly.
  try:
    dmi_out = _run_cmd(['sudo', '-n', 'dmidecode', '-t', 'memory'])
    if dmi_out:
      total_mb = 0
      for line in dmi_out.split('\n'):
        line = line.strip()
        if line.startswith('Size:') and 'No Module Installed' not in line:
            parts = line.split()
            if len(parts) >= 3:
                if parts[2] == 'GB':
                    total_mb += int(parts[1]) * 1024
                elif parts[2] == 'MB':
                    total_mb += int(parts[1])
      if total_mb > 0:
        return total_mb / 1024.0
  except Exception:
    pass

  # Method 2: Fallback to lshw
  try:
    lshw_out = _run_cmd(['lshw', '-class', 'memory', '-json'])
    if lshw_out:
      data = json.loads(lshw_out)
      total_bytes = 0
      nodes = data if isinstance(data, list) else [data]
      for node in nodes:
        if node.get('id') == 'memory':
          size = node.get('size', 0)
          if size:
            return int(size) / (1024**3)
  except Exception:
    pass

  return None

def platform_details():
  sys_os = platform.system()
  arch = platform.machine()
  cpu_cores = os.cpu_count() or 1

  try:
    ram_bytes = os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')
  except (AttributeError, ValueError):
    ram_bytes = 0

  total_storage, used_storage, free_storage = shutil.disk_usage('/')

  ukeys = ['system', 'node', 'release', 'version', 'machine']
  uname = dict(zip(ukeys + ['processor'], list(platform.uname())))
  os_uname = dict(zip(ukeys, list(os.uname())))

  details = {
    "os": sys_os,
    "architecture": arch,
    "ip_address": _get_ip_address(),
    "cpu_cores": cpu_cores,
    "ram_bytes": ram_bytes,
    "ram_gb": round(ram_bytes / (1024**3), 2),
    "ram_hardware_gb": round(ram_bytes / (1024**3), 2),
    "storage_total_gb": round(total_storage / (1024**3), 2),
    "storage_free_gb": round(free_storage / (1024**3), 2),
    "unified_memory": False,
    "gpu_detected": "No Discrete GPU Detected",
    "vram_gb": 0.0,
    "tailscale_active": _is_tailscale_running(),
    "uname": uname,
    "os_uname": os_uname,
  }

  if sys_os == 'Darwin':
    details['gpu_detected'], _ = _get_mac_gpu()
    if arch == 'arm64':
      details['unified_memory'] = True
      vram_bytes = int(ram_bytes * 0.7)
      details['vram_gb'] = round(vram_bytes / (1024**3), 2)

  elif sys_os == 'Linux':
    details['gpu_detected'], vram_bytes = _get_linux_gpu(ram_bytes)
    hw_ram = _get_hardware_ram_linux()

    if hw_ram:
      details['ram_hardware_gb'] = float(hw_ram)

    cpu_info = _run_cmd(['cat', '/proc/cpuinfo'])
    if cpu_info and 'ryzen ai max' in cpu_info.lower():
      # Bulletproof heuristic for EVO-X2 (Strix Halo)
      # Force hardware RAM to 128.0 regardless of what lshw says, as UMA reserves hide it.
      details['ram_hardware_gb'] = 128.0
      details['gpu_detected'] = "AMD Ryzen AI Max+ APU (Strix Halo)"
      details['unified_memory'] = True
      details['vram_gb'] = 96.0

    if vram_bytes > 0:
      details['vram_gb'] = round(vram_bytes / (1024**3), 2)
    elif 'GB10' in details['gpu_detected'] or 'Blackwell' in details['gpu_detected']:
      details['unified_memory'] = True
      details['vram_gb'] = details.get('ram_hardware_gb', details['ram_gb'])

  return details

_TIER_ROLE_MENUS = {
  "2": (
    [
      "  [1] Compute node (provides access to large LLMs)",
      "  [2] Control node without runner (control + execution + archive)",
      "  [3] Control node with all planes",
    ],
    {
      "1": "compute",
      "2": "control,execution,archive",
      "3": "control,compute,execution,archive",
    },
  ),
  "3A": (
    [
      "  [1] Compute node (provides access to large LLMs)",
      "  [2] Archive node (vector databases and observability)",
      "  [3] Control node without runner (control + execution)",
      "  [4] Control node with runner (control + execution + compute)",
    ],
    {
      "1": "compute",
      "2": "archive",
      "3": "control,execution",
      "4": "control,execution,compute",
    },
  ),
  "3E": (
    [
      "  [1] Compute node (provides access to large LLMs)",
      "  [2] Execution node (sandboxes and volatile CI workloads)",
      "  [3] Control node without runner (control + archive)",
      "  [4] Control node with runner (control + archive + compute)",
    ],
    {
      "1": "compute",
      "2": "execution",
      "3": "control,archive",
      "4": "control,archive,compute",
    },
  ),
  "4": (
    [
      "  [1] Compute node (provides access to large LLMs)",
      "  [2] Execution node (sandboxes and volatile CI workloads)",
      "  [3] Archive node (vector databases and observability)",
      "  [4] Control node without runner (control only)",
      "  [5] Control node with runner (control + compute)",
    ],
    {
      "1": "compute",
      "2": "execution",
      "3": "archive",
      "4": "control",
      "5": "control,compute",
    },
  ),
}


def _resolve_tier(raw_tier):
  """Prompt or normalize target cluster tier string (0, 1, 2, 3A, 3E, or 4)."""
  if raw_tier:
    return raw_tier.strip().upper()
  border = "=" * 80
  print(border)
  print(" Meta(Agent) Cluster Profiler")
  print(border)
  print("What tier is this host in?")
  print("  [0]  Tier 0: The Day 1 Minilith (Constrained dual-use laptop)")
  print("  [1]  Tier 1: The Month 2 Monolith (Dedicated Mini-PC, all-in-one)")
  print("  [2]  Tier 2: Data Sovereignty (Adds Compute Node)")
  print("  [3A] Tier 3A: Archive Extraction (Adds Archive Node)")
  print("  [3E] Tier 3E: Sandbox Extraction (Adds Execution Node)")
  print("  [4]  Tier 4: The Distributed Farm (4 Nodes)")
  valid_tiers = ("0", "1", "2", "3A", "3E", "4")
  while True:
    choice = input("Enter tier [0]: ").strip().upper() or "0"
    if choice in valid_tiers:
      return choice
    print("Please enter a valid tier (0, 1, 2, 3A, 3E, 4).")


def _resolve_planes(tier, raw_planes):
  """Resolve comma-separated structural planes assigned to this host."""
  if raw_planes:
    return [p.strip() for p in raw_planes.split(",") if p.strip()]
  if tier in ("0", "1"):
    return ["control", "compute", "execution", "archive"]
  menu_lines, role_map = _TIER_ROLE_MENUS[tier]
  print(f"\nWhat role does this node play in your Tier {tier} cluster?")
  for line in menu_lines:
    print(line)
  valid_keys = sorted(role_map.keys())
  while True:
    choice = input("Enter choice [1]: ").strip() or "1"
    if choice in role_map:
      return role_map[choice].split(",")
    print(f"Invalid choice. Choose from: {', '.join(valid_keys)}.")


def _resolve_flags_and_order(args):
  """Resolve WAN access boolean, headless server boolean, and priority list."""
  wan_in = args.wan.lower()
  if wan_in in ("y", "n", "yes", "no"):
    require_wan = wan_in in ("y", "yes")
  else:
    print("\nDo you require remote WAN access to your cluster while traveling,")
    print("or the ability to receive external webhooks (e.g., Telegram bots)?")
    while True:
      ans = input("Require WAN access? [Y/n]: ").strip().lower()
      if ans in ("", "y", "yes"):
        require_wan = True
        break
      if ans in ("n", "no"):
        require_wan = False
        break

  hl_in = args.headless.lower()
  if hl_in in ("y", "n", "yes", "no"):
    is_headless = hl_in in ("y", "yes")
  else:
    ts_running = _is_tailscale_running()
    prompt_hl = "Y/n" if ts_running else "y/N"
    print("\nIs this machine running as a headless server (accessed via SSH)?")
    while True:
      ans = input(f"Headless server? [{prompt_hl}]: ").strip().lower()
      if ans == "":
        is_headless = ts_running
        break
      if ans in ("y", "yes"):
        is_headless = True
        break
      if ans in ("n", "no"):
        is_headless = False
        break

  valid_opts = {"safety", "cost", "resources"}
  if args.order:
    order_prefs = [p.strip().lower() for p in args.order.split(",") if p.strip()]
  else:
    default_order = "cost,safety,resources"
    print("\nPlease specify your priority order for provider selection.")
    print("Example: " + default_order)
    while True:
      raw_ord = input(f"Enter priority order [{default_order}]: ").strip().lower()
      cand = default_order if not raw_ord else raw_ord
      parts = [p.strip() for p in cand.split(",") if p.strip()]
      if len(parts) == 3 and set(parts) == valid_opts:
        order_prefs = parts
        break
      print("Invalid input. Provide 'safety', 'cost', and 'resources'.")
  return require_wan, is_headless, order_prefs

def main():
  """Generate or update local node hardware and provider profile.json."""
  parser = argparse.ArgumentParser(
    description="Generate a Meta(Agent) hardware and provider profile."
  )
  parser.add_argument("-t", "--tier", type=str, default="")
  parser.add_argument("-p", "--planes", type=str, default="")
  parser.add_argument("-w", "--wan", type=str, default="")
  parser.add_argument("-hl", "--headless", type=str, default="")
  parser.add_argument("-o", "--order", type=str, default="")
  args = parser.parse_args()

  tier = _resolve_tier(args.tier)
  planes = _resolve_planes(tier, args.planes)
  require_wan, is_headless, order_prefs = _resolve_flags_and_order(args)

  agent_root = core.HostPaths.inferAgentRoot(__file__)
  existing_prof = core.HostPaths.resolveProfilePath(agent_root)
  if existing_prof.is_file():
    profile = json.loads(existing_prof.read_text(encoding="utf-8"))
  else:
    profile = {
      "cluster_id": f"metaclaw-cluster-{str(uuid.uuid4())[:8]}",
      "nodes": [],
    }

  hw_details = platform_details()
  hostname = socket.gethostname()
  planner = taxonomy.ClusterPlanner(agent_root=agent_root)
  profile = planner.updateCluster(
    profile,
    hostname,
    tier,
    planes,
    hw_details,
    require_wan,
    is_headless,
    order_prefs,
  )
  state_prof = core.HostPaths.resolveAgentStateDir(agent_root) / "profile.json"
  state_prof.parent.mkdir(parents=True, exist_ok=True)
  state_prof.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
  if (agent_root / "profile.json") != state_prof:
    (agent_root / "profile.json").unlink(missing_ok=True)

  print(
    f"\n[Profile] Node '{hostname}' registered as Tier {tier} "
    f"representing planes: {', '.join(planes)}."
  )
  wan_str = (
    "Enabled (Bare-Metal Lifeline)"
    if (require_wan and is_headless)
    else ("Enabled (Dockerized)" if require_wan else "Disabled")
  )
  print(f"[Profile] Network mesh (Tailscale) set to: {wan_str}")
  prefs_str = " > ".join(p.capitalize() for p in order_prefs)
  print(f"[Profile] Priorities set to: {prefs_str}")
  print(
    f"[Profile] Cluster state updated in {state_prof}.\n"
    "Run 'make apply' or 'make wizard' to enact changes."
  )

if __name__ == '__main__':
  main()
