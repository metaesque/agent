"""Zero-CWD Docker layer and Hugging Face shard puller for distributed vLLM."""

import http.client
import json
import os
from pathlib import Path
import re
import shlex
import socket
import subprocess
import sys
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
import urllib.parse
import urllib.request

from mxy.agent import core  # HostPaths, SecretStore


class _UnixDockerConnection(http.client.HTTPConnection):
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


class VllmPuller:
    """Stages vLLM Docker images and Hugging Face shards with peer sync."""

    DEFAULT_IMAGE: str = "eugr/spark-vllm:latest"
    SHELL_ENV_PREFIXES: Tuple[str, ...] = (
        "VLLM_",
        "MESH_",
        "ACTIVE_",
        "HF_",
        "EXTERNAL_",
    )

    def __init__(
        self,
        agent_root: Optional[Path] = None,
        environ: Optional[Mapping[str, str]] = None,
        stream: Optional[Any] = None,
    ) -> None:
        """Initialize puller anchored to agent_root with optional env/stream."""
        self.environ: Dict[str, str] = dict(
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else core.HostPaths.inferAgentRoot(environ=self.environ)
        )
        self.stream: Any = stream if stream is not None else sys.stdout

    def _emit(self, line: str) -> None:
        """Write one telemetry line to the configured output stream."""
        self.stream.write(f"{line}\n")
        if hasattr(self.stream, "flush"):
            self.stream.flush()

    @staticmethod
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

    @staticmethod
    def formatEta(seconds: float) -> str:
        """Format remaining seconds into compact h/m/s ETA notation."""
        sec = max(0, int(seconds))
        if sec >= 3600:
            return f"{sec // 3600}h{(sec % 3600) // 60:02d}m"
        if sec >= 60:
            return f"{sec // 60}m{sec % 60:02d}s"
        return f"{sec}s"

    @staticmethod
    def parseImageRef(image_ref: str) -> Tuple[str, str]:
        """Split a Docker image reference into repository and tag components."""
        clean = image_ref.strip()
        last_slash = clean.rfind("/")
        last_colon = clean.rfind(":")
        if last_colon > last_slash:
            return clean[:last_colon], clean[last_colon + 1 :]
        return clean, "latest"

    @staticmethod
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

    def loadConfig(self) -> Dict[str, str]:
        """Merge process env, state/agent dotenvs, and vLLM SecretStore."""
        cfg: Dict[str, str] = dict(self.environ)
        state_root = core.HostPaths.resolveAgentStateDir(
            self.agent_root, environ=cfg
        )
        vllm_dir = self.agent_root / "services" / "runners" / "vllm"
        for env_file in (
            state_root / "services" / "runners" / "vllm" / ".env",
            state_root / ".env",
            state_root / ".env.cluster",
            vllm_dir / ".env",
            self.agent_root / ".env",
        ):
            self._readDotenv(env_file, cfg)
        store = core.SecretStore(agent_root=self.agent_root, environ=cfg)
        for scope in (vllm_dir, self.agent_root):
            for key, val in store.loadScope(scope).items():
                if key not in cfg and val is not None:
                    cfg[str(key)] = str(val)
        return cfg

    @classmethod
    def formatShellEnv(cls, cfg: Mapping[str, str]) -> str:
        """Emit POSIX sh export statements with shell-quoted values."""
        lines: List[str] = []
        for key in sorted(cfg):
            if key.isidentifier() and key.startswith(cls.SHELL_ENV_PREFIXES):
                lines.append(f"export {key}={shlex.quote(str(cfg[key]))}")
        return "\n".join(lines)

    @classmethod
    def parseDockerEvent(
        cls,
        evt: Mapping[str, Any],
        layers: Dict[str, Dict[str, Any]],
        now: float,
    ) -> Optional[str]:
        """Update per-layer byte state from a Docker JSON event."""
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
        if isinstance(detail, Mapping) and status == "Downloading":
            cur = int(detail.get("current") or 0)
            tot = int(detail.get("total") or 0)
            if rec["t0"] is None:
                rec["t0"] = now
            rec["tot"] = max(int(rec["tot"]), tot)
            rec["cur"] = max(int(rec["cur"]), cur)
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
                        f"  [Layer {layer_id}] {cls.formatBytes(rec['tot'])} "
                        f"downloaded in {dt:.1f}s ({mbs:.1f} MB/s)"
                    )
        return None

    def _streamDockerPull(
        self,
        resp: http.client.HTTPResponse,
        tag: str,
        log_interval: float,
        t_start: float,
    ) -> None:
        """Read Docker pull JSON stream and emit periodic throughput logs."""
        layers: Dict[str, Dict[str, Any]] = {}
        last_log = 0.0
        while True:
            raw_line = resp.readline()
            if not raw_line:
                break
            now = time.time()
            for piece in raw_line.decode("utf-8", errors="ignore").splitlines():
                if not piece.strip():
                    continue
                receipt = self.parseDockerEvent(json.loads(piece), layers, now)
                if receipt:
                    self._emit(receipt)
            if layers and (now - last_log >= log_interval):
                last_log = now
                cur_b = sum(int(r["cur"]) for r in layers.values())
                tot_b = sum(int(r["tot"]) for r in layers.values())
                done_n = sum(1 for r in layers.values() if r["pulled"])
                if tot_b > 0:
                    dt = max(0.1, now - t_start)
                    mbs = (cur_b / (1024**2)) / dt
                    pct = (cur_b / tot_b) * 100.0
                    rem = (
                        ((tot_b - cur_b) / max(1.0, cur_b / dt))
                        if cur_b > 0
                        else 0.0
                    )
                    self._emit(
                        f"  [Image {tag}] {self.formatBytes(cur_b)} / "
                        f"{self.formatBytes(tot_b)} ({pct:5.1f}%) | "
                        f"{mbs:5.1f} MB/s | layers {done_n}/{len(layers)} | "
                        f"ETA {self.formatEta(rem)}"
                    )

    def pullDockerImage(
        self,
        image_ref: str,
        sock_path: str = "/var/run/docker.sock",
        log_interval: float = 3.0,
    ) -> None:
        """Pull image_ref via Docker socket API with per-layer throughput logs."""
        chk = subprocess.run(
            ["docker", "image", "inspect", image_ref],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if chk.returncode == 0:
            self._emit(f"[Docker] Image {image_ref} already present locally.")
            return
        if not Path(sock_path).exists():
            self._emit(f"[Docker] Pulling {image_ref} via CLI fallback...")
            subprocess.run(["docker", "pull", image_ref], check=True)
            return

        repo, tag = self.parseImageRef(image_ref)
        self._emit(f"[Docker] Pulling {repo}:{tag} with layer telemetry...")
        conn = _UnixDockerConnection(sock_path=sock_path)
        q_repo = urllib.parse.quote(repo, safe="")
        q_tag = urllib.parse.quote(tag, safe="")
        conn.request("POST", f"/images/create?fromImage={q_repo}&tag={q_tag}")
        resp = conn.getresponse()
        if resp.status >= 400:
            body = resp.read().decode("utf-8", errors="replace")
            conn.close()
            raise RuntimeError(f"Docker pull HTTP {resp.status}: {body}")

        t_start = time.time()
        try:
            self._streamDockerPull(resp, tag, log_interval, t_start)
        finally:
            conn.close()
        self._emit(
            f"[Docker] Completed {image_ref} in {time.time() - t_start:.1f}s."
        )

    @classmethod
    def discoverPeerRoots(
        cls, cluster_root: Path = Path("/mnt/cluster")
    ) -> List[Path]:
        """Discover peer hub_local shard roots under /mnt/cluster/ext first."""
        roots: List[Path] = []
        seen: set[Path] = set()
        ext_root = cluster_root / "ext"
        candidates: List[Path] = []
        direct_ext = ext_root / "huggingface" / "hub_local"
        if direct_ext.is_dir():
            candidates.append(direct_ext)
        if ext_root.is_dir():
            candidates.extend(sorted(ext_root.glob("*/huggingface/hub_local")))
        if cluster_root.is_dir():
            candidates.extend(
                sorted(
                    cluster_root.glob("*/external/metaclaw/huggingface/hub_local")
                )
            )
            candidates.extend(
                sorted(
                    cluster_root.glob(
                        "*/home/*/external/metaclaw/huggingface/hub_local"
                    )
                )
            )
        for cand in candidates:
            if not cand.is_dir():
                continue
            resolved = cand.resolve()
            if resolved not in seen:
                seen.add(resolved)
                roots.append(cand)
        return roots

    def _copyPeerFile(
        self,
        spath: Path,
        dpath: Path,
        rel: Path,
        idx: int,
        total_files: int,
        log_interval: float,
    ) -> None:
        """Stream one peer shard file atomically via .part with MB/s telemetry."""
        fsize = spath.stat().st_size
        if dpath.is_file() and dpath.stat().st_size == fsize:
            return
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
                    self._emit(
                        f"  [{idx:02d}/{total_files:02d}] {rel}: "
                        f"{self.formatBytes(copied)} / {self.formatBytes(fsize)} | "
                        f"{mbs:.1f} MB/s"
                    )
        part.replace(dpath)
        dt = max(0.05, time.time() - t0)
        if fsize >= 1024 * 1024:
            self._emit(
                f"  [OK {idx:02d}/{total_files:02d}] {rel} "
                f"({self.formatBytes(fsize)}) copied in {dt:.1f}s "
                f"({(fsize / (1024**2)) / dt:.1f} MB/s)"
            )

    def copyFromPeerCache(
        self,
        repo_id: str,
        dest_dir: Path,
        peer_roots: Sequence[Path],
        log_interval: float = 2.0,
    ) -> bool:
        """Mirror a completed peer snapshot over ClawDisk with MB/s logs."""
        src_dir = next(
            (
                cand
                for root in peer_roots
                for cand in [root / repo_id]
                if (cand / ".complete_sha").is_file()
                and cand.resolve() != dest_dir.resolve()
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
        self._emit(
            f"[Peer Sync] Mirroring {repo_id} ({self.formatBytes(grand_tot)}, "
            f"{len(payload_files)} files) from {src_dir}..."
        )
        for idx, spath in enumerate(payload_files, 1):
            rel = spath.relative_to(src_dir)
            self._copyPeerFile(
                spath, dest_dir / rel, rel, idx, len(payload_files), log_interval
            )
        dest_dir.mkdir(parents=True, exist_ok=True)
        (dest_dir / ".complete_sha").write_text(
            (src_dir / ".complete_sha").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        return True

    def fetchHfManifest(
        self, repo_id: str, token: str = ""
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

    def _downloadOneShard(
        self,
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
        """Download or resume one Hugging Face file with MB/s and ETA logs."""
        dest = dest_dir / rname
        if dest.is_file() and fsize > 0 and dest.stat().st_size == fsize:
            self._emit(
                f"  [Cached {idx:02d}/{count:02d}] {rname} "
                f"({self.formatBytes(fsize)})"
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
            use_append = resume > 0 and getattr(resp, "status", 200) == 206
            mode = "ab" if use_append else "wb"
            if not use_append:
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
                        rate = max(1.0, (done - resume) / dt)
                        mbs = ((done - resume) / (1024**2)) / dt
                        f_pct = (done / fsize * 100.0) if fsize > 0 else 100.0
                        cum = prior_bytes + done
                        t_pct = (
                            (cum / grand_tot * 100.0) if grand_tot > 0 else 100.0
                        )
                        rem = (grand_tot - cum) / rate
                        self._emit(
                            f"  [{idx:02d}/{count:02d}] {rname}: "
                            f"{self.formatBytes(done)} / {self.formatBytes(fsize)} "
                            f"({f_pct:5.1f}%) | {mbs:5.1f} MB/s | total "
                            f"{self.formatBytes(cum)} / {self.formatBytes(grand_tot)} "
                            f"({t_pct:5.1f}%) | ETA {self.formatEta(rem)}"
                        )
        part.replace(dest)
        dt = max(0.05, time.time() - t0)
        avg_mbs = (max(0, done - resume) / (1024**2)) / dt
        self._emit(
            f"  [OK {idx:02d}/{count:02d}] {rname} ({self.formatBytes(done)}) "
            f"in {dt:.1f}s ({avg_mbs:.1f} MB/s) | total "
            f"{self.formatBytes(prior_bytes + done)} / {self.formatBytes(grand_tot)}"
        )
        return done

    def pullHfModel(
        self,
        repo_id: str,
        hf_root: Path,
        token: str = "",
        peer_roots: Optional[Sequence[Path]] = None,
        log_interval: float = 3.0,
    ) -> Path:
        """Stage repo_id under hf_root/hub_local via local, peer, or WAN."""
        dest_dir = hf_root / "hub_local" / repo_id
        stamp = dest_dir / ".complete_sha"
        if (
            stamp.is_file()
            and (dest_dir / "config.json").is_file()
            and not any(dest_dir.rglob("*.part"))
        ):
            sha_local = stamp.read_text(encoding="utf-8").strip()[:8]
            self._emit(
                f"[HF] {repo_id}@{sha_local} already staged locally at {dest_dir}."
            )
            return dest_dir

        candidates = (
            list(peer_roots)
            if peer_roots is not None
            else self.discoverPeerRoots()
        )
        if self.copyFromPeerCache(
            repo_id, dest_dir, candidates, log_interval=log_interval
        ):
            return dest_dir

        sha, files = self.fetchHfManifest(repo_id, token=token)
        grand_tot = sum(sz for _, sz in files)
        self._emit(
            f"[HF] Staging {repo_id}@{sha[:8]} ({len(files)} files, "
            f"{self.formatBytes(grand_tot)}) -> {dest_dir}"
        )
        opener = urllib.request.build_opener(_CrossHostAuthRedirect)
        cum = 0
        for idx, (rname, fsize) in enumerate(files, 1):
            cum += self._downloadOneShard(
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
        self._emit(
            f"[HF] Completed staging {repo_id} ({self.formatBytes(cum)})."
        )
        return dest_dir

    def stageAll(
        self,
        image_only: bool = False,
        models_only: bool = False,
        interval: float = 3.0,
    ) -> int:
        """Stage configured vLLM container image and Hugging Face shards."""
        cfg = self.loadConfig()
        ext_dir = Path(
            cfg.get("EXTERNAL_DRIVE_PATH")
            or core.HostPaths.resolveExternalDir(self.agent_root, environ=cfg)
        )
        hf_root = ext_dir / "huggingface"
        hf_root.mkdir(parents=True, exist_ok=True)

        if not models_only:
            img = str(cfg.get("VLLM_IMAGE") or self.DEFAULT_IMAGE).strip()
            self.pullDockerImage(img, log_interval=interval)

        if not image_only:
            token = str(cfg.get("HF_TOKEN") or "").strip()
            primary = str(cfg.get("VLLM_MODEL_ID") or "").strip()
            extra = [
                m.strip()
                for m in str(cfg.get("VLLM_SPECIALTY_MODELS") or "").split()
                if m.strip()
            ]
            for repo_id in dict.fromkeys([m for m in [primary, *extra] if m]):
                if not repo_id.startswith("change_me_to_"):
                    self.pullHfModel(
                        repo_id, hf_root, token=token, log_interval=interval
                    )
        return 0
