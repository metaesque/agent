"""LiteLLM startup patch for chunked embeddings, tool scoping, and multi-node routing."""

import copy
import json
import os
from pathlib import Path
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple
import uuid
import yaml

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


def chunked_encode_queries(self: Any, docs: Sequence[str], **kwargs: Any) -> List[Any]:
    """Encode router utterances in bounded <=100-item batches."""
    items = list(docs or [])
    if not items:
        return []
    raw_batch = int(os.environ.get("LITELLM_EMBED_BATCH_SIZE", "90") or "90")
    batch_size = max(1, min(raw_batch, 100))
    all_embeddings: List[Any] = []

    for idx in range(0, len(items), batch_size):
        chunk = items[idx : idx + batch_size]
        try:
            embeds = self.litellm_router_instance.embedding(
                input=chunk, model=self.name, **kwargs
            )
            rows = (
                embeds["data"]
                if isinstance(embeds, Mapping)
                else getattr(embeds, "data", [])
            )
            ordered = sorted(
                rows,
                key=lambda r: (
                    r["index"] if isinstance(r, Mapping) else getattr(r, "index", 0)
                ),
            )
            all_embeddings.extend(
                r["embedding"] if isinstance(r, Mapping) else r.embedding
                for r in ordered
            )
        except Exception as exc:
            raise ValueError(
                f"[PATCH] Router embedding batch failed at offset {idx}: {exc}"
            ) from exc
    return all_embeddings


def extractDeclaredTools(data: Mapping[str, Any]) -> Set[str]:
    """Extract active function tool names declared on the completion request."""
    opt = data.get("optional_params")
    opt_map = opt if isinstance(opt, Mapping) else {}
    choice = data.get("tool_choice") or opt_map.get("tool_choice")
    if isinstance(choice, str) and choice.strip().lower() == "none":
        return set()

    declared: Set[str] = set()
    for seq in (
        data.get("tools"),
        data.get("functions"),
        opt_map.get("tools"),
        opt_map.get("functions"),
    ):
        if not isinstance(seq, Sequence) or isinstance(seq, (str, bytes)):
            continue
        for item in seq:
            if not isinstance(item, Mapping):
                continue
            fn_obj = item.get("function")
            raw_name = (
                fn_obj.get("name")
                if isinstance(fn_obj, Mapping)
                else item.get("name")
            )
            if isinstance(raw_name, str) and raw_name.strip():
                declared.add(raw_name.strip())
    return declared


def parseToolPayload(
    content: Any, declared_tools: Set[str]
) -> Optional[Tuple[str, str]]:
    """Parse stringified JSON tool call strictly matching declared_tools."""
    if not declared_tools or not isinstance(content, str):
        return None
    clean = content.strip()
    if clean.startswith("```json"):
        clean = clean[7:]
    elif clean.startswith("```"):
        clean = clean[3:]
    if clean.endswith("```"):
        clean = clean[:-3]
    clean = clean.strip()

    start = clean.find("{")
    end = clean.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(clean[start : end + 1])
    except ValueError:
        return None
    if not isinstance(parsed, dict):
        return None

    cand_name = parsed.get("name")
    if not isinstance(cand_name, str) or cand_name not in declared_tools:
        return None
    if "parameters" not in parsed and "arguments" not in parsed:
        return None
    raw_args = (
        parsed["parameters"] if "parameters" in parsed else parsed["arguments"]
    )
    if isinstance(raw_args, dict):
        return cand_name, json.dumps(raw_args)
    if isinstance(raw_args, str):
        try:
            loaded_args = json.loads(raw_args)
        except ValueError:
            return None
        if isinstance(loaded_args, dict):
            return cand_name, raw_args
    return None


def _splitUrls(raw_urls: str) -> List[str]:
    """Parse and deduplicate a comma-separated list of endpoint base URLs."""
    return list(
        dict.fromkeys(u.strip() for u in str(raw_urls or "").split(",") if u.strip())
    )


def _sanitizeParamsForProvider(
    params: Dict[str, Any], model_id: str
) -> None:
    """Strip provider-incompatible context, stop, and vLLM extra_body keys."""
    if not model_id:
        return
    if model_id.startswith("openai/"):
        params.pop("num_ctx", None)
        if params.get("stop") == ["assistant\n", "<|eot|>"]:
            params.pop("stop", None)
        return
    if isinstance(params.get("extra_body"), Mapping):
        extra = dict(params["extra_body"])
        extra.pop("chat_template_kwargs", None)
        if extra:
            params["extra_body"] = extra
        else:
            params.pop("extra_body", None)
    if model_id.startswith("gemini/"):
        params.pop("num_ctx", None)
        if params.get("stop") == ["assistant\n", "<|eot|>"]:
            params.pop("stop", None)

def expandComputeDeployments(
    cfg: Mapping[str, Any], environ: Mapping[str, str]
) -> Dict[str, Any]:
    """Expand asymmetric tier runner URLs and sanitize provider-specific params."""
    cloned = copy.deepcopy(dict(cfg))
    mesh_ip = str(environ.get("MESH_BIND_IP") or "").strip()
    local_mesh_url = (
        f"http://{mesh_ip}:11434"
        if mesh_ip and mesh_ip not in ("127.0.0.1", "0.0.0.0", "localhost")
        else ""
    )

    shared_urls = _splitUrls(environ.get("COMPUTE_RUNNER_URLS", ""))
    med_explicit = _splitUrls(environ.get("MEDIUM_RUNNER_URLS", ""))
    comp_explicit = _splitUrls(environ.get("COMPLEX_RUNNER_URLS", ""))
    simp_id = str(environ.get("SIMPLE_MODEL_ID") or "")
    med_id = str(environ.get("MEDIUM_MODEL_ID") or "")
    comp_id = str(environ.get("COMPLEX_MODEL_ID") or "")

    local_prefixes = ("ollama_chat/", "ollama/", "openai/")
    med_urls = (
        med_explicit
        if len(med_explicit) > 1
        else (
            shared_urls
            if not med_explicit
            and len(shared_urls) > 1
            and (not med_id or med_id.startswith(("ollama_chat/", "ollama/")))
            else []
        )
    )
    comp_urls = (
        comp_explicit
        if len(comp_explicit) > 1
        else (
            shared_urls
            if not comp_explicit
            and len(shared_urls) > 1
            and (not comp_id or comp_id.startswith(("ollama_chat/", "ollama/")))
            else []
        )
    )

    tier_specs: Dict[str, Tuple[str, List[str]]] = {
        "os.environ/SIMPLE_MODEL_API_BASE": (simp_id, []),
        "os.environ/MEDIUM_MODEL_API_BASE": (
            med_id,
            med_urls if (not med_id or med_id.startswith(local_prefixes)) else [],
        ),
        "os.environ/COMPLEX_MODEL_API_BASE": (
            comp_id,
            comp_urls if (not comp_id or comp_id.startswith(local_prefixes)) else [],
        ),
    }

    expanded_models: List[Dict[str, Any]] = []
    for entry in cloned.get("model_list") or []:
        params = entry.get("litellm_params") or {}
        api_base = str(params.get("api_base") or "")
        spec = tier_specs.get(api_base)
        if spec is not None and len(spec[1]) > 1:
            t_model_id, urls = spec
            for url in urls:
                item = copy.deepcopy(entry)
                item["litellm_params"]["api_base"] = url
                _sanitizeParamsForProvider(item["litellm_params"], t_model_id)
                item.setdefault("model_info", {})[
                    "supports_function_calling"
                ] = True
                expanded_models.append(item)
        else:
            item = copy.deepcopy(entry)
            if spec is not None:
                t_model_id, _ = spec
                if t_model_id.startswith("openai/"):
                    if api_base == "os.environ/MEDIUM_MODEL_API_BASE" and len(med_explicit) == 1:
                        item["litellm_params"]["api_base"] = med_explicit[0]
                    elif api_base == "os.environ/COMPLEX_MODEL_API_BASE" and len(comp_explicit) == 1:
                        item["litellm_params"]["api_base"] = comp_explicit[0]
                _sanitizeParamsForProvider(item["litellm_params"], t_model_id)
            if (
                local_mesh_url
                and api_base == "http://host.docker.internal:11434"
            ):
                item["litellm_params"]["api_base"] = local_mesh_url
            expanded_models.append(item)
    cloned["model_list"] = expanded_models
    return cloned


_MAX_COST_MAP_BYTES = 450000
_RETAINED_COST_PREFIXES: Tuple[str, ...] = (
    "gemini/",
    "gemini-2.",
    "gemini-3.",
    "gemini-embedding",
    "gpt-4.1",
    "gpt-4o",
    "o3",
    "o4-mini",
    "openai/gpt-4.1",
    "openai/gpt-4o",
    "openai/o3",
    "openai/o4-mini",
    "claude-3-5",
    "claude-3-7",
    "claude-sonnet-4",
    "claude-opus-4",
    "anthropic/claude-sonnet-4",
    "anthropic/claude-opus-4",
    "deepseek/",
    "deepseek-",
)
_EXCLUDED_COST_PREFIXES: Tuple[str, ...] = (
    "ft:",
    "bedrock/",
    "vertex_ai",
    "azure/",
    "azure_ai/",
    "sagemaker/",
    "oci/",
    "fireworks_ai/",
    "together_ai/",
    "groq/",
    "novita/",
    "openrouter/",
    "vercel_ai_gateway/",
    "cloudflare/",
    "watsonx/",
    "snowflake/",
)
_ORIG_LOAD_LOCAL_COST_MAP: Optional[Any] = None


def _isRetainedCostKey(model_key: str) -> bool:
    """Return True when model_key belongs in the compact proxy cost catalog."""
    if model_key == "sample_spec":
        return True
    if model_key.startswith(_EXCLUDED_COST_PREFIXES):
        return False
    return model_key.startswith(_RETAINED_COST_PREFIXES)


def buildLocalTierCostEntries(
    environ: Mapping[str, str]
) -> Dict[str, Dict[str, Any]]:
    """Build zero-cost local tier entries and active runner model metadata."""
    zero_base = {
        "input_cost_per_token": 0.0,
        "output_cost_per_token": 0.0,
        "mode": "chat",
        "supports_function_calling": True,
    }
    entries: Dict[str, Dict[str, Any]] = {
        "judge-model": {
            **zero_base,
            "litellm_provider": "ollama_chat",
            "max_input_tokens": 16384,
            "max_output_tokens": 1024,
            "max_tokens": 1024,
        },
        "simple-model": {
            **zero_base,
            "litellm_provider": "ollama_chat",
            "max_input_tokens": 32768,
            "max_output_tokens": 4096,
            "max_tokens": 4096,
        },
        "medium-model": {
            **zero_base,
            "litellm_provider": "openai",
            "max_input_tokens": 65536,
            "max_output_tokens": 8192,
            "max_tokens": 8192,
        },
        "complex-model": {
            **zero_base,
            "litellm_provider": "openai",
            "max_input_tokens": 131072,
            "max_output_tokens": 32768,
            "max_tokens": 32768,
            "supports_reasoning": True,
        },
        "litellm/complex-model": {
            **zero_base,
            "litellm_provider": "openai",
            "max_input_tokens": 131072,
            "max_output_tokens": 32768,
            "max_tokens": 32768,
            "supports_reasoning": True,
        },
    }
    for g_tag in ("ollama/gemma4:e4b", "ollama_chat/gemma4:e4b", "gemma4:e4b"):
        entries[g_tag] = {
            **zero_base,
            "litellm_provider": "ollama_chat",
            "max_input_tokens": 32768,
            "max_output_tokens": 4096,
            "max_tokens": 4096,
        }
    for ds_tag in (
        "openai/deepseek-ai/DeepSeek-V4-Flash-0731",
        "deepseek-ai/DeepSeek-V4-Flash-0731",
    ):
        entries[ds_tag] = {
            **zero_base,
            "litellm_provider": "openai",
            "max_input_tokens": 131072,
            "max_output_tokens": 32768,
            "max_tokens": 32768,
            "supports_reasoning": True,
        }
    for env_key, max_in, max_out in (
        ("SIMPLE_MODEL_ID", 32768, 4096),
        ("MEDIUM_MODEL_ID", 65536, 8192),
        ("COMPLEX_MODEL_ID", 131072, 32768),
    ):
        mod_id = str(environ.get(env_key) or "").strip()
        if mod_id.startswith(("ollama_chat/", "ollama/", "openai/")):
            prov = "openai" if mod_id.startswith("openai/") else "ollama_chat"
            entries[mod_id] = {
                **zero_base,
                "litellm_provider": prov,
                "max_input_tokens": max_in,
                "max_output_tokens": max_out,
                "max_tokens": max_out,
            }
    return entries


def buildFilteredCostMap(
    raw_map: Optional[Mapping[str, Any]] = None,
    environ: Optional[Mapping[str, str]] = None,
    max_bytes: int = _MAX_COST_MAP_BYTES,
) -> Dict[str, Dict[str, Any]]:
    """Filter LiteLLM backup pricing below 500 KB and overlay local zero-cost tiers."""
    env = environ if environ is not None else os.environ
    source: Mapping[str, Any] = {}
    if raw_map is not None:
        source = raw_map
    else:
        try:
            from importlib.resources import files

            backup_path = files("litellm").joinpath(
                "model_prices_and_context_window_backup.json"
            )
            loaded_src = json.loads(backup_path.read_text(encoding="utf-8"))
            if isinstance(loaded_src, Mapping):
                source = loaded_src
        except Exception:
            source = {}

    filtered: Dict[str, Dict[str, Any]] = {}
    for key, val in source.items():
        if isinstance(val, Mapping) and _isRetainedCostKey(str(key)):
            entry = dict(val)
            entry.pop("aliases", None)
            filtered[str(key)] = entry

    cloud_defaults: Mapping[str, Tuple[float, float, int, int, str]] = {
        "gemini/gemini-2.5-flash-lite": (1e-7, 4e-7, 1048576, 65536, "chat"),
        "gemini/gemini-2.5-flash": (3e-7, 2.5e-6, 1048576, 65536, "chat"),
        "gemini/gemini-2.5-pro": (1.25e-6, 1e-5, 1048576, 65536, "chat"),
        "gemini/gemini-3-flash-preview": (3e-7, 2.5e-6, 1048576, 65536, "chat"),
        "gemini/gemini-3-pro-preview": (2e-6, 1.2e-5, 1048576, 65536, "chat"),
        "gemini/gemini-3.1-flash-lite-preview": (1e-7, 4e-7, 1048576, 65536, "chat"),
        "gemini/gemini-3.1-pro-preview": (2e-6, 1.2e-5, 1048576, 65536, "chat"),
        "gemini/gemini-embedding-001": (1.5e-7, 0.0, 8192, 0, "embedding"),
    }
    for c_key, (in_c, out_c, max_in, max_out, mode) in cloud_defaults.items():
        filtered.setdefault(
            c_key,
            {
                "litellm_provider": "gemini",
                "input_cost_per_token": in_c,
                "output_cost_per_token": out_c,
                "max_input_tokens": max_in,
                "max_output_tokens": max_out,
                "mode": mode,
                "supports_function_calling": mode == "chat",
            },
        )

    local_entries = buildLocalTierCostEntries(env)
    protected = set(local_entries.keys()) | set(cloud_defaults.keys()) | {"sample_spec"}
    filtered.update(local_entries)

    removable = sorted((k for k in filtered if k not in protected), reverse=True)
    while removable and len(json.dumps(filtered, indent=2).encode("utf-8")) > max_bytes:
        filtered.pop(removable.pop(0), None)
    return filtered


def writeFilteredCostMap(
    output_path: str | Path,
    environ: Optional[Mapping[str, str]] = None,
    raw_map: Optional[Mapping[str, Any]] = None,
    max_bytes: int = _MAX_COST_MAP_BYTES,
) -> Path:
    """Compile and persist deterministic <500 KB model_cost_map.json to state."""
    dest = Path(output_path).expanduser().resolve()
    filtered = buildFilteredCostMap(
        raw_map=raw_map, environ=environ, max_bytes=max_bytes
    )
    rendered = json.dumps(filtered, indent=2, sort_keys=True) + "\n"
    encoded = rendered.encode("utf-8")
    if len(encoded) > max_bytes:
        raise ValueError(f"Filtered cost map exceeded {max_bytes}B ({len(encoded)}B).")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.is_file() or dest.read_text(encoding="utf-8") != rendered:
        dest.write_text(rendered, encoding="utf-8")
    print(
        f"[COST-MAP] Ready at {dest} ({len(filtered)} models, {len(encoded)} bytes).",
        flush=True,
    )
    return dest


def applyFilteredCostMap(environ: Mapping[str, str]) -> Dict[str, Dict[str, Any]]:
    """Bind filtered cost map into litellm.model_cost and local reload hooks."""
    global _ORIG_LOAD_LOCAL_COST_MAP
    cost_path = Path(
        str(environ.get("LITELLM_COST_MAP_PATH") or "/app/model_cost_map.json")
    )
    loaded: Optional[Dict[str, Dict[str, Any]]] = None
    if cost_path.is_file():
        try:
            raw = json.loads(cost_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and raw:
                loaded = dict(raw)
        except (OSError, ValueError):
            loaded = None

    filtered = (
        {**loaded, **buildLocalTierCostEntries(environ)}
        if loaded is not None
        else buildFilteredCostMap(None, environ)
    )
    if _HAS_LITELLM and litellm is not None:
        from litellm.litellm_core_utils.get_model_cost_map import GetModelCostMap

        if _ORIG_LOAD_LOCAL_COST_MAP is None:
            _ORIG_LOAD_LOCAL_COST_MAP = GetModelCostMap.load_local_model_cost_map
        litellm.model_cost = copy.deepcopy(filtered)
        GetModelCostMap.load_local_model_cost_map = staticmethod(  # type: ignore[method-assign]
            lambda _m=filtered: copy.deepcopy(_m)
        )
        GetModelCostMap._backup_model_count = len(filtered)
        try:
            from litellm.cost_calculator import _invalidate_model_cost_lowercase_map

            _invalidate_model_cost_lowercase_map()
        except Exception:
            pass
    return filtered

def prepareRuntimeArgs(
    argv: Sequence[str],
    environ: Mapping[str, str],
    runtime_cfg_path: str = "/tmp/litellm_runtime_config.yaml",
) -> List[str]:
    """Handle --write-cost-map CLI or write expanded runtime proxy config."""
    args = list(argv)
    if "--write-cost-map" in args:
        flag_idx = args.index("--write-cost-map")
        if flag_idx + 1 >= len(args):
            raise ValueError("--write-cost-map requires an output file path.")
        writeFilteredCostMap(args[flag_idx + 1], environ=environ)
        raise SystemExit(0)

    for idx, tok in enumerate(args):
        cfg_arg: Optional[str] = None
        inline = False
        if tok in ("--config", "-c") and idx + 1 < len(args):
            cfg_arg = args[idx + 1]
        elif tok.startswith("--config="):
            cfg_arg = tok.split("=", 1)[1]
            inline = True
        if not cfg_arg or not Path(cfg_arg).is_file():
            continue
        loaded = yaml.safe_load(Path(cfg_arg).read_text(encoding="utf-8")) or {}
        expanded = expandComputeDeployments(loaded, environ)
        if expanded != loaded:
            Path(runtime_cfg_path).write_text(
                yaml.safe_dump(expanded, sort_keys=False), encoding="utf-8"
            )
            if inline:
                args[idx] = f"--config={runtime_cfg_path}"
            else:
                args[idx + 1] = runtime_cfg_path
        break
    return args


def registerOllamaModels(environ: Mapping[str, str]) -> None:
    """Apply filtered cost map and register local runner tags for tool calls."""
    if not _HAS_LITELLM or litellm is None:
        return
    applyFilteredCostMap(environ)
    candidates = {
        "ollama_chat/gemma4:e4b",
        str(environ.get("SIMPLE_MODEL_ID") or "").strip(),
        str(environ.get("MEDIUM_MODEL_ID") or "").strip(),
        str(environ.get("COMPLEX_MODEL_ID") or "").strip(),
    }
    registry: Dict[str, Dict[str, Any]] = {}
    for model_id in candidates:
        if model_id.startswith("ollama_chat/"):
            registry[model_id] = {
                "litellm_provider": "ollama_chat",
                "mode": "chat",
                "input_cost_per_token": 0.0,
                "output_cost_per_token": 0.0,
                "supports_function_calling": True,
            }
        elif model_id.startswith("openai/"):
            registry[model_id] = {
                "litellm_provider": "openai",
                "mode": "chat",
                "input_cost_per_token": 0.0,
                "output_cost_per_token": 0.0,
                "supports_function_calling": True,
            }
    if registry:
        try:
            litellm.register_model(registry)
        except Exception as exc:
            print(f"[PATCH] Warning: register_model failed: {exc}", flush=True)


class ToolCallInterceptor(CustomLogger):
    """Coerces stringified JSON tool calls strictly matching declared tools."""

    async def async_post_call_success_hook(
        self, data: dict, user_api_key_dict: Any, response: Any
    ) -> Any:
        """Transform stringified JSON into tool_calls when request declared tool."""
        try:
            req_map = data if isinstance(data, Mapping) else {}
            declared = extractDeclaredTools(req_map)
            if not declared:
                return response
            choices = getattr(response, "choices", None) or []
            if not choices:
                return response
            choice = choices[0]
            message = getattr(choice, "message", None)
            if message is None or getattr(message, "tool_calls", None):
                return response

            matched = parseToolPayload(getattr(message, "content", None), declared)
            if matched is not None:
                tool_name, args_json = matched
                message.content = None
                message.tool_calls = [
                    ChatCompletionMessageToolCall(
                        id=f"call_{uuid.uuid4().hex[:16]}",
                        type="function",
                        function=Function(name=tool_name, arguments=args_json),
                    )
                ]
                choice.finish_reason = "tool_calls"
                print(
                    f"[INTERCEPTOR] Coerced declared tool_call: {tool_name}",
                    flush=True,
                )
            return response
        except Exception as exc:
            print(f"[INTERCEPTOR] Hook error: {exc}", flush=True)
            return response


LiteLLMRouterEncoder.encode_queries = chunked_encode_queries
if _HAS_LITELLM and litellm is not None:
    registerOllamaModels(os.environ)
    existing = list(getattr(litellm, "callbacks", None) or [])
    if not any(isinstance(cb, ToolCallInterceptor) for cb in existing):
        existing.append(ToolCallInterceptor())
    litellm.callbacks = existing

if __name__ == "__main__":
    sys.argv = prepareRuntimeArgs(sys.argv, os.environ)
    run_server()
