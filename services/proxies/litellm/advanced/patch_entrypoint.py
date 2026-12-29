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
    """Strip Ollama-only num_ctx and Llama stop tokens on openai/ vLLM tiers."""
    if model_id.startswith("openai/"):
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

    tier_specs: Dict[str, Tuple[str, List[str]]] = {}
    if not med_id or med_id.startswith(local_prefixes):
        tier_specs["os.environ/MEDIUM_MODEL_API_BASE"] = (med_id, med_urls)
    if not comp_id or comp_id.startswith(local_prefixes):
        tier_specs["os.environ/COMPLEX_MODEL_API_BASE"] = (comp_id, comp_urls)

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


def prepareRuntimeArgs(
    argv: Sequence[str],
    environ: Mapping[str, str],
    runtime_cfg_path: str = "/tmp/litellm_runtime_config.yaml",
) -> List[str]:
    """Write runtime config when multi-node or mesh-IP rewrites are active."""
    args = list(argv)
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
    """Register active ollama_chat and local openai/ vLLM tags for tool calls."""
    if not _HAS_LITELLM or litellm is None:
        return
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
                "supports_function_calling": True,
            }
        elif model_id.startswith("openai/"):
            registry[model_id] = {
                "litellm_provider": "openai",
                "mode": "chat",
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
