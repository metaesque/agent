"""Fail-closed local-farm LiteLLM proxy route guard for private diary sessions."""

import ipaddress
import os
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple
from urllib.parse import urlparse

from mxy.agent import core  # HostPaths


class DiaryRouteGuard:
    """Resolves local-farm litellm-proxy routes and blocks cloud endpoints/models."""

    DEFAULT_HOST = "127.0.0.1"
    DEFAULT_PORT = 4000
    LITELLM_REL_PATH = "services/proxies/litellm"
    ALLOWED_NETS: Tuple[Any, ...] = (
        ipaddress.ip_network("127.0.0.0/8"),
        ipaddress.ip_network("10.0.0.0/8"),
        ipaddress.ip_network("172.16.0.0/12"),
        ipaddress.ip_network("192.168.0.0/16"),
        ipaddress.ip_network("100.64.0.0/10"),
        ipaddress.ip_network("::1/128"),
        ipaddress.ip_network("fc00::/7"),
        ipaddress.ip_network("fe80::/10"),
    )
    LOCAL_HOSTS = frozenset({"localhost", "localhost.localdomain"})
    LOCAL_SUFFIXES: Tuple[str, ...] = (".ts.net", ".local", ".lan", ".internal")
    CLOUD_MODEL_PREFIXES: Tuple[str, ...] = (
        "gemini/",
        "gemini-",
        "vertex_ai/",
        "openai/",
        "gpt-",
        "o1-",
        "o3-",
        "o4-",
        "anthropic/",
        "claude-",
        "xai/",
        "grok-",
        "bedrock/",
        "azure/",
        "cohere/",
        "mistral/",
        "perplexity/",
        "groq/",
        "together_ai/",
        "openrouter/",
    )

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        *,
        environ: Optional[Mapping[str, str]] = None,
    ) -> None:
        """Bind zero-CWD HostPaths anchor and optional environment mapping."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else core.HostPaths.inferAgentRoot(environ=self.environ)
        )

    @classmethod
    def isLocalHost(cls, host: str) -> bool:
        """Return True strictly for loopback, RFC1918 LAN, or Tailscale hosts."""
        raw = str(host or "").strip().lower().rstrip(".")
        if not raw:
            return False
        if raw.startswith("[") and raw.endswith("]"):
            raw = raw[1:-1]
        if raw in cls.LOCAL_HOSTS:
            return True
        if any(raw.endswith(sfx) and len(raw) > len(sfx) for sfx in cls.LOCAL_SUFFIXES):
            return True
        try:
            addr = ipaddress.ip_address(raw)
        except ValueError:
            return False
        return any(addr in net for net in cls.ALLOWED_NETS)

    @classmethod
    def isCloudModel(cls, model: str) -> bool:
        """Return True when model slug maps to a hosted cloud LLM provider."""
        clean = str(model or "").strip().lower()
        return bool(clean) and any(
            clean.startswith(pfx) for pfx in cls.CLOUD_MODEL_PREFIXES
        )

    @classmethod
    def validateEndpoint(
        cls, url: str, *, allow_cloud: bool = False
    ) -> Dict[str, Any]:
        """Validate proxy URL and fail closed on non-LAN destinations."""
        raw = str(url or "").strip()
        if not raw:
            raise ValueError("Local diary proxy URL must be non-empty.")
        parsed = urlparse(raw)
        if str(parsed.scheme or "").lower() not in ("http", "https"):
            raise ValueError(f"Unsupported proxy scheme in {raw!r}.")
        host = str(parsed.hostname or "").strip().lower()
        if not host:
            raise ValueError(f"Missing hostname in proxy URL {raw!r}.")
        local = cls.isLocalHost(host)
        if not local and not allow_cloud:
            raise ValueError(
                f"Fail-closed: refused non-LAN diary proxy {raw!r} (host={host!r})."
            )
        return {
            "ok": True,
            "url": raw.rstrip("/"),
            "host": host,
            "port": parsed.port,
            "is_local": local,
        }

    @classmethod
    def validateModel(
        cls, model: str, *, allow_cloud: bool = False
    ) -> Dict[str, Any]:
        """Validate model route and fail closed on cloud upstream prefixes."""
        clean = str(model or "").strip()
        if not clean:
            raise ValueError("Diary model route must be non-empty.")
        cloud = cls.isCloudModel(clean)
        if cloud and not allow_cloud:
            raise ValueError(
                f"Fail-closed: refused cloud model route {clean!r} for local diary."
            )
        return {"ok": True, "model": clean, "is_cloud": cloud}

    def _readStateDotenv(self) -> Dict[str, str]:
        """Read non-placeholder KEY=VALUE pairs from state/agent dotenv files."""
        state_root = core.HostPaths.resolveAgentStateDir(
            self.agent_root, environ=self.environ
        )
        proxy_state = core.HostPaths.resolveTargetStateDir(
            self.agent_root / self.LITELLM_REL_PATH,
            self.agent_root,
            environ=self.environ,
        )
        parsed: Dict[str, str] = {}
        for path in (
            proxy_state / ".env",
            state_root / ".env",
            state_root / ".env.cluster",
        ):
            if not path.is_file():
                continue
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for raw_ln in lines:
                ln = raw_ln.strip()
                if not ln or ln.startswith("#") or "=" not in ln:
                    continue
                k, v = ln.split("=", 1)
                ck, cv = k.strip(), v.strip().strip("\"'")
                if (
                    ck
                    and cv
                    and ck not in parsed
                    and not cv.startswith(core.HostPaths.PLACEHOLDER_PREFIX)
                ):
                    parsed[ck] = cv
        return parsed

    def resolveLocalProxyUrl(
        self,
        explicit_url: Optional[str] = None,
        *,
        allow_cloud: bool = False,
    ) -> str:
        """Resolve local-farm litellm-proxy /v1 URL via HostPaths and validate."""
        dotenv = self._readStateDotenv()
        cand = str(explicit_url or "").strip()
        if not cand:
            cand = str(
                self.environ.get("LITELLM_API_BASE")
                or dotenv.get("LITELLM_API_BASE")
                or ""
            ).strip()
        if not cand:
            host = str(
                self.environ.get("ACTIVE_LITELLM_HOST")
                or dotenv.get("ACTIVE_LITELLM_HOST")
                or self.environ.get("MESH_BIND_IP")
                or dotenv.get("MESH_BIND_IP")
                or self.DEFAULT_HOST
            ).strip()
            raw_port = str(
                self.environ.get("LITELLM_PORT")
                or dotenv.get("LITELLM_PORT")
                or self.DEFAULT_PORT
            ).strip()
            port = int(raw_port) if raw_port.isdigit() else self.DEFAULT_PORT
            cand = f"http://{host}:{port}/v1"
        return str(self.validateEndpoint(cand, allow_cloud=allow_cloud)["url"])

    def guardRoute(
        self,
        model: str,
        *,
        explicit_url: Optional[str] = None,
        allow_cloud: bool = False,
    ) -> Dict[str, Any]:
        """Resolve and validate both local proxy URL and model route atomically."""
        url = self.resolveLocalProxyUrl(
            explicit_url=explicit_url, allow_cloud=allow_cloud
        )
        ep = self.validateEndpoint(url, allow_cloud=allow_cloud)
        md = self.validateModel(model, allow_cloud=allow_cloud)
        return {
            "ok": True,
            "url": ep["url"],
            "host": ep["host"],
            "port": ep["port"],
            "model": md["model"],
            "is_local": ep["is_local"],
            "is_cloud": md["is_cloud"],
        }
