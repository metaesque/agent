"""Thin zero-side-effect LiteLLM proxy startup wrapper over LitellmRuntimePatcher."""

import os
from pathlib import Path
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

_SCRIPT_DIR = Path(__file__).resolve().parent
if len(_SCRIPT_DIR.parents) > 3:
    _AGENT_ROOT = _SCRIPT_DIR.parents[3]
    for _py_dir in (
        _AGENT_ROOT / "lib" / "python",
        _AGENT_ROOT.parent / "core" / "lib" / "python",
    ):
        if _py_dir.is_dir() and str(_py_dir) not in sys.path:
            sys.path.insert(0, str(_py_dir))

from mxy.agent import services  # LitellmRuntimePatcher  # noqa: E402

try:
    import litellm
    from litellm.integrations.custom_logger import CustomLogger
    from litellm.proxy.proxy_cli import run_server
    from litellm.router_strategy.auto_router.litellm_encoder import (
        LiteLLMRouterEncoder,
    )
    from litellm.types.utils import ChatCompletionMessageToolCall, Function

    _HAS_LITELLM = True
except ModuleNotFoundError:  # pragma: no cover - host unit test fallback
    litellm = None  # type: ignore[assignment]
    _HAS_LITELLM = False

    class CustomLogger:  # type: ignore[no-redef]
        """Fallback CustomLogger base when litellm is absent on host."""

    class LiteLLMRouterEncoder:  # type: ignore[no-redef]
        """Fallback encoder stub for host-side monkey-patch testing."""

    class Function:  # type: ignore[no-redef]
        """Fallback OpenAI Function call container for host unit tests."""

        def __init__(self, name: str, arguments: str) -> None:
            """Bind function name and serialized JSON arguments."""
            self.name = name
            self.arguments = arguments

    class ChatCompletionMessageToolCall:  # type: ignore[no-redef]
        """Fallback OpenAI tool_call container for host unit tests."""

        def __init__(self, id: str, type: str, function: Function) -> None:
            """Bind tool call identifier, call type, and Function payload."""
            self.id = id
            self.type = type
            self.function = function

    def run_server() -> None:  # type: ignore[misc]
        """Raise runtime error if server boot is invoked without litellm."""
        raise RuntimeError("litellm package is required to run proxy server.")


def chunked_encode_queries(
    self: Any, docs: Sequence[str], **kwargs: Any
) -> List[Any]:
    """Encode router utterances in bounded <=100-item batches."""
    return services.LitellmRuntimePatcher.chunkedEncodeQueries(
        self, docs, **kwargs
    )


def extractDeclaredTools(data: Mapping[str, Any]) -> Set[str]:
    """Extract active function tool names declared on the completion request."""
    return services.LitellmRuntimePatcher.extractDeclaredTools(data)


def parseToolPayload(
    content: Any, declared_tools: Set[str]
) -> Optional[Tuple[str, str]]:
    """Parse stringified JSON tool call strictly matching declared_tools."""
    return services.LitellmRuntimePatcher.parseToolPayload(
        content, declared_tools
    )


def expandComputeDeployments(
    cfg: Mapping[str, Any], environ: Mapping[str, str]
) -> Dict[str, Any]:
    """Expand asymmetric tier runner URLs and sanitize provider-specific params."""
    return services.LitellmRuntimePatcher.expandComputeDeployments(cfg, environ)


def buildLocalTierCostEntries(
    environ: Mapping[str, str]
) -> Dict[str, Dict[str, Any]]:
    """Build zero-cost local tier entries and active runner model metadata."""
    return services.LitellmRuntimePatcher.buildLocalTierCostEntries(environ)


def buildFilteredCostMap(
    raw_map: Optional[Mapping[str, Any]] = None,
    environ: Optional[Mapping[str, str]] = None,
    max_bytes: int = 450000,
) -> Dict[str, Dict[str, Any]]:
    """Filter LiteLLM backup pricing below 500 KB and overlay local tiers."""
    return services.LitellmRuntimePatcher.buildFilteredCostMap(
        raw_map=raw_map, environ=environ, max_bytes=max_bytes
    )


def writeFilteredCostMap(
    output_path: str | Path,
    environ: Optional[Mapping[str, str]] = None,
    raw_map: Optional[Mapping[str, Any]] = None,
    max_bytes: int = 450000,
) -> Path:
    """Compile and persist deterministic <500 KB model_cost_map.json."""
    return services.LitellmRuntimePatcher.writeFilteredCostMap(
        output_path, environ=environ, raw_map=raw_map, max_bytes=max_bytes
    )


def _resolveCostMapHooks() -> Tuple[Optional[Any], Optional[Any]]:
    """Resolve optional LiteLLM GetModelCostMap class and cache invalidator."""
    if not _HAS_LITELLM or litellm is None:
        return None, None
    from litellm.litellm_core_utils.get_model_cost_map import GetModelCostMap

    inv_fn = None
    try:
        from litellm.cost_calculator import _invalidate_model_cost_lowercase_map

        inv_fn = _invalidate_model_cost_lowercase_map
    except Exception:
        inv_fn = None
    return GetModelCostMap, inv_fn


def applyFilteredCostMap(environ: Mapping[str, str]) -> Dict[str, Dict[str, Any]]:
    """Bind filtered cost map into litellm.model_cost and local reload hooks."""
    cost_cls, inv_fn = _resolveCostMapHooks()
    return services.LitellmRuntimePatcher.applyFilteredCostMap(
        environ, litellm_mod=litellm, cost_map_cls=cost_cls, invalidate_fn=inv_fn
    )


def prepareRuntimeArgs(
    argv: Sequence[str],
    environ: Mapping[str, str],
    runtime_cfg_path: str = "/tmp/litellm_runtime_config.yaml",
) -> List[str]:
    """Handle --write-cost-map CLI or write expanded runtime proxy config."""
    return services.LitellmRuntimePatcher.prepareRuntimeArgs(
        argv, environ, runtime_cfg_path=runtime_cfg_path
    )


def registerOllamaModels(environ: Mapping[str, str]) -> None:
    """Apply filtered cost map and register local runner tags for tool calls."""
    if not _HAS_LITELLM or litellm is None:
        return
    cost_cls, inv_fn = _resolveCostMapHooks()
    services.LitellmRuntimePatcher.installRuntimeHooks(
        environ,
        litellm_mod=litellm,
        logger_base=CustomLogger,
        tool_call_cls=ChatCompletionMessageToolCall,
        function_cls=Function,
        cost_map_cls=cost_cls,
        invalidate_fn=inv_fn,
    )


class ToolCallInterceptor(CustomLogger):
    """Coerces stringified JSON tool calls strictly matching declared tools."""

    async def async_post_call_success_hook(
        self, data: dict, user_api_key_dict: Any, response: Any
    ) -> Any:
        """Transform stringified JSON into tool_calls when request declared tool."""
        _ = user_api_key_dict
        return services.LitellmRuntimePatcher.coerceToolCallResponse(
            data,
            response,
            tool_call_cls=ChatCompletionMessageToolCall,
            function_cls=Function,
        )


def main(
    argv: Optional[Sequence[str]] = None,
    environ: Optional[Mapping[str, str]] = None,
) -> int:
    """Install LiteLLM runtime hooks, rewrite runtime config, and run server."""
    env = environ if environ is not None else os.environ
    args = list(sys.argv if argv is None else argv)
    sys.argv = prepareRuntimeArgs(args, env)
    cost_cls, inv_fn = _resolveCostMapHooks()
    services.LitellmRuntimePatcher.installRuntimeHooks(
        env,
        litellm_mod=litellm if _HAS_LITELLM else None,
        encoder_cls=LiteLLMRouterEncoder,
        logger_base=CustomLogger,
        tool_call_cls=ChatCompletionMessageToolCall,
        function_cls=Function,
        cost_map_cls=cost_cls,
        invalidate_fn=inv_fn,
    )
    run_server()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
