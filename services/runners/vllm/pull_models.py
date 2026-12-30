#!/usr/bin/env python3
"""Zero-CWD Docker layer and Hugging Face shard puller with speed telemetry."""

import argparse
import http.client
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
import urllib.parse
import urllib.request

_SERVICE_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SERVICE_DIR.parents[2]
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths, SecretStore  # noqa: E402


class UnixDockerConnection(http.client.HTTPConnection):
    """HTTPConnection speaking over the local /var/run/docker.sock UNIX socket."""

    def __init__(
        self, sock_path: str = "/var/run/docker.sock", timeout: int = 3600
    ) -> None:
        """Bind UNIX domain socket path and stream timeout."""
        super().__init__("localhost", timeout=timeout)
        self.sock_path = sock_path

    def connect(self) -> None:
        """Open AF_UNIX stream connection to the local Docker daemon."""
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self.sock_path)
        self.sock = sock


class _CrossHostAuthRedirect(urllib.request.HTTPRedirectHandler):
    """Strip Authorization headers when Hugging Face redirects to S3/CDN hosts."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        """Build redirected request without leaking HF Bearer tokens to CDN."""
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is None:
            return None
        orig_host = urllib.parse.urlparse(req.full_url).hostname or ""
        new_host = urllib.parse.urlparse(newurl).hostname or ""
        if orig_host != new_host:
            redirected.headers.pop("Authorization", None)
            redirected.unredirected_hdrs.pop("Authorization", None)
        return redirected


def formatBytes(num_bytes: float) -> str:
    """Format a raw byte count into human-readable KB, MB, or GB units."""
    val = float(max(0.0, num_bytes))
    if val >= 1024**3:
        return f"{val / (1024**3):.2f} GB"
    if val >= 1024**2:
        return f"{val / (1024**2):.1f} MB"
    if val >= 1024:
        return f"{val / 1024:.1f} KB"
    return f"{int(val)} B"


def formatEta(seconds: float) -> str:
    """Format remaining seconds into compact h/m/s ETA notation."""
    sec = max(0, int(seconds))
    if sec >= 3600:
        return f"{sec // 3600}h{(sec % 3600) // 60:02d}m"
    if sec >= 60:
        return f"{sec // 60}m{sec % 60:02d}s"
    return f"{sec}s"


def parseImageRef(image_ref: str) -> Tuple[str, str]:
    """Split a Docker image reference into repository and tag components."""
    clean = image_ref.strip()
    last_slash = clean.rfind("/")
    last_colon = clean.rfind(":")
    if last_colon > last_slash:
        return clean[:last_colon], clean[last_colon + 1 :]
    return clean, "latest"


def _readDotenv(env_path: Path, out: Dict[str, str]) -> None:
    """Populate missing KEY=VALUE entries from a dotenv file on disk."""
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, val = line.split("=", 1)
            clean_k = key.strip()
            if clean_k and clean_k not in out:
                out[clean_k] = val.strip().strip("\"'")


def loadVllmConfig(agent_root: Path) -> Dict[str, str]:
    """Merge process env, evacuated state/agent dotenvs, and vLLM SecretStore."""
    cfg: Dict[str, str] = dict(os.environ)
    state_root = core.HostPaths.resolveAgentStateDir(agent_root, environ=cfg)
    vllm_dir = agent_root / "services" / "runners" / "vllm"
    for env_file in (
        state_root / "services" / "runners" / "vllm" / ".env",
        state_root / ".env",
        state_root / ".env.cluster",
        vllm_dir / ".env",
        agent_root / ".env",
    ):
        _readDotenv(env_file, cfg)
    store = core.SecretStore(agent_root=agent_root, environ=cfg)
    for scope in (vllm_dir, agent_root):
        for key, val in store.loadScope(scope).items():
            if key not in cfg and val is not None:
                cfg[str(key)] = str(val)
    return cfg


def parseDockerEvent(
    evt: Mapping[str, Any],
    layers: Dict[str, Dict[str, Any]],
    now: float,
) -> Optional[str]:
    """Update per-layer byte state from a Docker JSON event and emit receipts."""
    if evt.get("error"):
        raise RuntimeError(str(evt["error"]).strip())
    layer_id = str(evt.get("id") or "").strip()
    status = str(evt.get("status") or "").strip()
    if not layer_id or not re.fullmatch(r"[0-9a-f]{12}", layer_id):
        return None
    rec = layers.setdefault(
        layer_id,
        {"cur": 0, "tot": 0, "t0": None, "dl_done": False, "pulled": False},
    )
    detail = evt.get("progressDetail")
    if isinstance(detail, Mapping):
        cur = int(detail.get("current") or 0)
        tot = int(detail.get("total") or 0)
        if status == "Downloading":
            if rec["t0"] is None:
                rec["t0"] = now
            if tot > rec["tot"]:
                rec["tot"] = tot
            if cur > rec["cur"]:
                rec["cur"] = cur
    if status == "Already exists":
        rec["dl_done"] = True
        rec["pulled"] = True
    elif status in ("Download complete", "Pull complete"):
        if status == "Pull complete":
            rec["pulled"] = True
        if not rec["dl_done"]:
            rec["dl_done"] = True
            if rec["tot"] > 0:
                rec["cur"] = rec["tot"]
            if rec["tot"] >= 1024 * 1024 and rec["t0"] is not None:
                dt = max(0.05, now - float(rec["t0"]))
                mbs = (rec["tot"] / (1024**2)) / dt
                return (
                    f"  [Layer {layer_id}] {formatBytes(rec['tot'])} "
                    f"downloaded in {dt:.1f}s ({mbs:.1f} MB/s)"
                )
    return None


def pullDockerImage(
    image_ref: str,
    sock_path: str = "/var/run/docker.sock",
    log_interval: float = 3.0,
) -> None:
    """Pull image_ref via Docker socket API with per-layer sizes and MB/s speeds."""
    chk = subprocess.run(
        ["docker", "image", "inspect", image_ref],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if chk.returncode == 0:
        print(f"[Docker] Image {image_ref} already present locally.", flush=True)
        return
    if not Path(sock_path).exists():
        print(f"[Docker] Pulling {image_ref} via CLI fallback...", flush=True)
        subprocess.run(["docker", "pull", image_ref], check=True)
        return

    repo, tag = parseImageRef(image_ref)
    print(f"[Docker] Pulling {repo}:{tag} with layer telemetry...", flush=True)
    conn = UnixDockerConnection(sock_path=sock_path)
    q_repo = urllib.parse.quote(repo, safe="")
    q_tag = urllib.parse.quote(tag, safe="")
    conn.request("POST", f"/images/create?fromImage={q_repo}&tag={q_tag}")
    resp = conn.getresponse()
    if resp.status >= 400:
        body = resp.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Docker pull HTTP {resp.status}: {body}")

    layers: Dict[str, Dict[str, Any]] = {}
    t_start = time.time()
    last_log = 0.0
    while True:
        raw_line = resp.readline()
        if not raw_line:
            break
        now = time.time()
        for piece in raw_line.decode("utf-8", errors="ignore").splitlines():
            if not piece.strip():
                continue
            receipt = parseDockerEvent(json.loads(piece), layers, now)
            if receipt:
                print(receipt, flush=True)
        if layers and (now - last_log >= log_interval):
            last_log = now
            cur_b = sum(int(r["cur"]) for r in layers.values())
            tot_b = sum(int(r["tot"]) for r in layers.values())
            done_n = sum(1 for r in layers.values() if r["pulled"])
            if tot_b > 0:
                dt = max(0.1, now - t_start)
                mbs = (cur_b / (1024**2)) / dt
                pct = (cur_b / tot_b) * 100.0
                rem = ((tot_b - cur_b) / max(1.0, cur_b / dt)) if cur_b > 0 else 0
                print(
                    f"  [Image {tag}] {formatBytes(cur_b)} / {formatBytes(tot_b)} "
                    f"({pct:5.1f}%) | {mbs:5.1f} MB/s | "
                    f"layers {done_n}/{len(layers)} | ETA {formatEta(rem)}",
                    flush=True,
                )
    conn.close()
    print(
        f"[Docker] Completed {image_ref} in {time.time() - t_start:.1f}s.",
        flush=True,
    )


def fetchHfManifest(
    repo_id: str, token: str = ""
) -> Tuple[str, List[Tuple[str, int]]]:
    """Fetch commit SHA and per-file byte sizes from Hugging Face Hub API."""
    url = f"https://huggingface.co/api/models/{repo_id}?blobs=true"
    headers = {"User-Agent": "metaclaw-vllm-puller/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    sha = str(data.get("sha") or "main")
    files: List[Tuple[str, int]] = []
    for sib in data.get("siblings") or []:
        if not isinstance(sib, Mapping):
            continue
        rname = str(sib.get("rfilename") or "").strip()
        lfs = sib.get("lfs") if isinstance(sib.get("lfs"), Mapping) else {}
        size = int(sib.get("size") or lfs.get("size") or 0)
        if rname:
            files.append((rname, size))
    return sha, files


def copyFromPeerCache(
    repo_id: str,
    dest_dir: Path,
    peer_roots: Sequence[Path],
    log_interval: float = 2.0,
) -> bool:
    """Mirror a completed peer snapshot over 200GbE ClawDisk with MB/s logs."""
    src_dir = next(
        (
            cand
            for root in peer_roots
            for cand in [root / repo_id]
            if (cand / ".complete_sha").is_file() and cand.resolve() != dest_dir.resolve()
        ),
        None,
    )
    if src_dir is None:
        return False
    payload_files = sorted(
        p
        for p in src_dir.rglob("*")
        if p.is_file()
        and p.name != ".complete_sha"
        and not p.name.endswith(".part")
    )
    grand_tot = sum(p.stat().st_size for p in payload_files)
    print(
        f"[Peer Sync] Mirroring {repo_id} ({formatBytes(grand_tot)}, "
        f"{len(payload_files)} files) from {src_dir}...",
        flush=True,
    )
    for idx, spath in enumerate(payload_files, 1):
        rel = spath.relative_to(src_dir)
        dpath = dest_dir / rel
        fsize = spath.stat().st_size
        if dpath.is_file() and dpath.stat().st_size == fsize:
            continue
        dpath.parent.mkdir(parents=True, exist_ok=True)
        part = dpath.with_name(dpath.name + ".part")
        t0 = time.time()
        last_log = t0
        copied = 0
        with spath.open("rb") as fin, part.open("wb") as fout:
            while True:
                buf = fin.read(16 * 1024 * 1024)
                if not buf:
                    break
                fout.write(buf)
                copied += len(buf)
                now = time.time()
                if now - last_log >= log_interval:
                    last_log = now
                    mbs = (copied / (1024**2)) / max(0.05, now - t0)
                    print(
                        f"  [{idx:02d}/{len(payload_files):02d}] {rel}: "
                        f"{formatBytes(copied)} / {formatBytes(fsize)} | "
                        f"{mbs:.1f} MB/s",
                        flush=True,
                    )
        part.replace(dpath)
        dt = max(0.05, time.time() - t0)
        if fsize >= 1024 * 1024:
            print(
                f"  [OK {idx:02d}/{len(payload_files):02d}] {rel} "
                f"({formatBytes(fsize)}) copied in {dt:.1f}s "
                f"({(fsize / (1024**2)) / dt:.1f} MB/s)",
                flush=True,
            )
    dest_dir.mkdir(parents=True, exist_ok=True)
    (dest_dir / ".complete_sha").write_text(
        (src_dir / ".complete_sha").read_text(encoding="utf-8"), encoding="utf-8"
    )
    return True


def downloadOneShard(
    opener: urllib.request.OpenerDirector,
    repo_id: str,
    sha: str,
    rname: str,
    fsize: int,
    dest_dir: Path,
    token: str,
    idx: int,
    count: int,
    prior_bytes: int,
    grand_tot: int,
    log_interval: float,
) -> int:
    """Download or resume one Hugging Face file with size, MB/s, and ETA logs."""
    dest = dest_dir / rname
    if dest.is_file() and fsize > 0 and dest.stat().st_size == fsize:
        print(
            f"  [Cached {idx:02d}/{count:02d}] {rname} ({formatBytes(fsize)})",
            flush=True,
        )
        return fsize
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    resume = part.stat().st_size if part.is_file() else 0
    if fsize > 0 and resume > fsize:
        resume = 0
    q_path = urllib.parse.quote(rname, safe="/")
    url = f"https://huggingface.co/{repo_id}/resolve/{sha}/{q_path}"
    headers = {"User-Agent": "metaclaw-vllm-puller/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if resume > 0:
        headers["Range"] = f"bytes={resume}-"

    req = urllib.request.Request(url, headers=headers)
    t0 = time.time()
    last_log = t0
    with opener.open(req, timeout=120) as resp:
        mode = "ab" if (resume > 0 and getattr(resp, "status", 200) == 206) else "wb"
        if mode == "wb":
            resume = 0
        done = resume
        with part.open(mode) as fout:
            while True:
                chunk = resp.read(4 * 1024 * 1024)
                if not chunk:
                    break
                fout.write(chunk)
                done += len(chunk)
                now = time.time()
                if now - last_log >= log_interval:
                    last_log = now
                    dt = max(0.05, now - t0)
                    mbs = ((done - resume) / (1024**2)) / dt
                    f_pct = (done / fsize * 100.0) if fsize > 0 else 100.0
                    cum = prior_bytes + done
                    t_pct = (cum / grand_tot * 100.0) if grand_tot > 0 else 100.0
                    rem = (grand_tot - cum) / max(1.0, (done - resume) / dt)
                    print(
                        f"  [{idx:02d}/{count:02d}] {rname}: "
                        f"{formatBytes(done)} / {formatBytes(fsize)} ({f_pct:5.1f}%) | "
                        f"{mbs:5.1f} MB/s | total {formatBytes(cum)} / "
                        f"{formatBytes(grand_tot)} ({t_pct:5.1f}%) | "
                        f"ETA {formatEta(rem)}",
                        flush=True,
                    )
    part.replace(dest)
    dt = max(0.05, time.time() - t0)
    avg_mbs = (max(0, done - resume) / (1024**2)) / dt
    print(
        f"  [OK {idx:02d}/{count:02d}] {rname} ({formatBytes(done)}) "
        f"in {dt:.1f}s ({avg_mbs:.1f} MB/s) | "
        f"total {formatBytes(prior_bytes + done)} / {formatBytes(grand_tot)}",
        flush=True,
    )
    return done


def pullHfModel(
    repo_id: str,
    hf_root: Path,
    token: str = "",
    peer_roots: Optional[Sequence[Path]] = None,
    log_interval: float = 3.0,
) -> Path:
    """Stage repo_id under hf_root/hub_local/<repo_id> via local, peer, or WAN."""
    dest_dir = hf_root / "hub_local" / repo_id
    stamp = dest_dir / ".complete_sha"
    if (
        stamp.is_file()
        and (dest_dir / "config.json").is_file()
        and not any(dest_dir.rglob("*.part"))
    ):
        sha_local = stamp.read_text(encoding="utf-8").strip()[:8]
        print(
            f"[HF] {repo_id}@{sha_local} already staged locally at {dest_dir}.",
            flush=True,
        )
        return dest_dir

    candidates = (
        list(peer_roots)
        if peer_roots is not None
        else sorted(
            Path("/mnt/cluster").glob(
                "*/home/*/external/metaclaw/huggingface/hub_local"
            )
        )
    )
    if copyFromPeerCache(repo_id, dest_dir, candidates, log_interval=log_interval):
        return dest_dir

    sha, files = fetchHfManifest(repo_id, token=token)
    grand_tot = sum(sz for _, sz in files)
    print(
        f"[HF] Staging {repo_id}@{sha[:8]} ({len(files)} files, "
        f"{formatBytes(grand_tot)}) -> {dest_dir}",
        flush=True,
    )
    opener = urllib.request.build_opener(_CrossHostAuthRedirect)
    cum = 0
    for idx, (rname, fsize) in enumerate(files, 1):
        cum += downloadOneShard(
            opener,
            repo_id,
            sha,
            rname,
            fsize,
            dest_dir,
            token,
            idx,
            len(files),
            cum,
            grand_tot,
            log_interval,
        )
    stamp.write_text(f"{sha}\n", encoding="utf-8")
    print(f"[HF] Completed staging {repo_id} ({formatBytes(cum)}).", flush=True)
    return dest_dir


SHELL_ENV_PREFIXES: Tuple[str, ...] = (
    "VLLM_",
    "MESH_",
    "ACTIVE_",
    "HF_",
    "EXTERNAL_",
)


def formatShellEnv(cfg: Mapping[str, str]) -> str:
    """Emit POSIX sh export statements with shell-quoted values."""
    import shlex

    lines: List[str] = []
    for key in sorted(cfg):
        if key.isidentifier() and key.startswith(SHELL_ENV_PREFIXES):
            lines.append(f"export {key}={shlex.quote(str(cfg[key]))}")
    return "\n".join(lines)

def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI argument parser for vLLM image and model staging."""
    parser = argparse.ArgumentParser(
        description="Pull vLLM Docker image and Hugging Face shards with telemetry."
    )
    parser.add_argument("framework_root", nargs="?", default=None)
    parser.add_argument("--image-only", action="store_true")
    parser.add_argument("--models-only", action="store_true")
    parser.add_argument("--shell-env", action="store_true")
    parser.add_argument("--interval", type=float, default=3.0)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Stage assigned vLLM container image and Hugging Face model shards."""
    args = buildParser().parse_args(argv)
    agent_root = (
        Path(args.framework_root).expanduser().resolve()
        if args.framework_root
        else core.HostPaths.inferAgentRoot(_SERVICE_DIR)
    )
    cfg = loadVllmConfig(agent_root)
    if args.shell_env:
        rendered = formatShellEnv(cfg)
        if rendered:
            print(rendered, flush=True)
        return 0

    ext_dir = Path(
        cfg.get("EXTERNAL_DRIVE_PATH")
        or core.HostPaths.resolveExternalDir(agent_root, environ=cfg)
    )
    hf_root = ext_dir / "huggingface"
    hf_root.mkdir(parents=True, exist_ok=True)

    if not args.models_only:
        img = str(cfg.get("VLLM_IMAGE") or "eugr/spark-vllm:latest").strip()
        pullDockerImage(img, log_interval=args.interval)

    if not args.image_only:
        token = str(cfg.get("HF_TOKEN") or "").strip()
        primary = str(cfg.get("VLLM_MODEL_ID") or "").strip()
        extra = [
            m.strip()
            for m in str(cfg.get("VLLM_SPECIALTY_MODELS") or "").split()
            if m.strip()
        ]
        for repo_id in dict.fromkeys([m for m in [primary, *extra] if m]):
            if not repo_id.startswith("change_me_to_"):
                pullHfModel(
                    repo_id, hf_root, token=token, log_interval=args.interval
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
