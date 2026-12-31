"""Zero-side-effect LiteLLM cost-map, compute expansion, and tool hook patcher."""

import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import (
    Any,
    Callable,
    Dict,
    List,
    Mapping,
    Optional,
    Sequence,
    Set,
    Tuple,
)
import uuid
import yaml


class LitellmRuntimePatcher:
    """Provides deterministic LiteLLM proxy patches with zero import side effects."""

    MAX_COST_MAP_BYTES: int = 450000
    RETAINED_COST_PREFIXES: Tuple[str, ...] = (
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
    EXCLUDED_COST_PREFIXES: Tuple[str, ...] = (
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
    CLOUD_COST_DEFAULTS: Mapping[str, Tuple[float, float, int, int, str]] = {
        "gemini/gemini-2.5-flash-lite": (1e-7, 4e-7, 1048576, 65536, "chat"),
        "gemini/gemini-2.5-flash": (3e-7, 2.5e-6, 1048576, 65536, "chat"),
        "gemini/gemini-2.5-pro": (1.25e-6, 1e-5, 1048576, 65536, "chat"),
        "gemini/gemini-3-flash-preview": (3e-7, 2.5e-6, 1048576, 65536, "chat"),
        "gemini/gemini-3-pro-preview": (2e-6, 1.2e-5, 1048576, 65536, "chat"),
        "gemini/gemini-3.1-flash-lite-preview": (1e-7, 4e-7, 1048576, 65536, "chat"),
        "gemini/gemini-3.1-pro-preview": (2e-6, 1.2e-5, 1048576, 65536, "chat"),
        "gemini/gemini-embedding-001": (1.5e-7, 0.0, 8192, 0, "embedding"),
    }

    @classmethod
    def chunkedEncodeQueries(
        cls,
        encoder: Any,
        docs: Sequence[str],
        environ: Optional[Mapping[str, str]] = None,
        **kwargs: Any,
    ) -> List[Any]:
        """Encode router utterances in bounded <=100-item embedding batches."""
        items = list(docs or [])
        if not items:
            return []
        env = environ if environ is not None else os.environ
        raw_batch = int(env.get("LITELLM_EMBED_BATCH_SIZE", "90") or "90")
        batch_size = max(1, min(raw_batch, 100))
        embeddings: List[Any] = []
        for idx in range(0, len(items), batch_size):
            chunk = items[idx : idx + batch_size]
            try:
                embeds = encoder.litellm_router_instance.embedding(
                    input=chunk, model=encoder.name, **kwargs
                )
                rows = (
                    embeds["data"]
                    if isinstance(embeds, Mapping)
                    else getattr(embeds, "data", [])
                )
                ordered = sorted(
                    rows,
                    key=lambda r: (
                        r["index"]
                        if isinstance(r, Mapping)
                        else getattr(r, "index", 0)
                    ),
                )
                embeddings.extend(
                    r["embedding"] if isinstance(r, Mapping) else r.embedding
                    for r in ordered
                )
            except Exception as exc:
                raise ValueError(
                    f"[PATCH] Router embedding batch failed at offset {idx}: {exc}"
                ) from exc
        return embeddings

    @classmethod
    def extractDeclaredTools(cls, data: Mapping[str, Any]) -> Set[str]:
        """Extract active function tool names declared on the request."""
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
                raw = (
                    fn_obj.get("name")
                    if isinstance(fn_obj, Mapping)
                    else item.get("name")
                )
                if isinstance(raw, str) and raw.strip():
                    declared.add(raw.strip())
        return declared

    @classmethod
    def parseToolPayload(
        cls, content: Any, declared_tools: Set[str]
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
        start, end = clean.find("{"), clean.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            parsed = json.loads(clean[start : end + 1])
        except ValueError:
            return None
        if not isinstance(parsed, dict):
            return None
        name = parsed.get("name")
        if not isinstance(name, str) or name not in declared_tools:
            return None
        if "parameters" not in parsed and "arguments" not in parsed:
            return None
        raw_args = (
            parsed["parameters"] if "parameters" in parsed else parsed["arguments"]
        )
        if isinstance(raw_args, dict):
            return name, json.dumps(raw_args)
        if isinstance(raw_args, str):
            try:
                if isinstance(json.loads(raw_args), dict):
                    return name, raw_args
            except ValueError:
                return None
        return None

    @classmethod
    def coerceToolCallResponse(
        cls,
        data: Mapping[str, Any],
        response: Any,
        tool_call_cls: Optional[Any] = None,
        function_cls: Optional[Any] = None,
    ) -> Any:
        """Transform stringified JSON into tool_calls when declared in request."""
        try:
            req_map = data if isinstance(data, Mapping) else {}
            declared = cls.extractDeclaredTools(req_map)
            if not declared:
                return response
            choices = getattr(response, "choices", None) or []
            if not choices:
                return response
            choice = choices[0]
            message = getattr(choice, "message", None)
            if message is None or getattr(message, "tool_calls", None):
                return response
            matched = cls.parseToolPayload(getattr(message, "content", None), declared)
            if matched is None:
                return response
            tool_name, args_json = matched
            fn_factory = function_cls or SimpleNamespace
            tc_factory = tool_call_cls or SimpleNamespace
            message.content = None
            message.tool_calls = [
                tc_factory(
                    id=f"call_{uuid.uuid4().hex[:16]}",
                    type="function",
                    function=fn_factory(name=tool_name, arguments=args_json),
                )
            ]
            choice.finish_reason = "tool_calls"
            return response
        except Exception:
            return response

    @classmethod
    def buildInterceptorClass(
        cls,
        base_cls: type = object,
        tool_call_cls: Optional[Any] = None,
        function_cls: Optional[Any] = None,
    ) -> type:
        """Construct a CustomLogger subclass delegating tool-call coercion."""

        class _ToolCallInterceptor(base_cls):  # type: ignore[valid-type,misc]
            """Coerces stringified JSON tool calls strictly matching declared tools."""

            async def async_post_call_success_hook(
                self, data: dict, user_api_key_dict: Any, response: Any
            ) -> Any:
                """Transform stringified JSON into tool_calls when declared."""
                _ = user_api_key_dict
                return cls.coerceToolCallResponse(
                    data,
                    response,
                    tool_call_cls=tool_call_cls,
                    function_cls=function_cls,
                )

        _ToolCallInterceptor.__name__ = "ToolCallInterceptor"
        return _ToolCallInterceptor

    @staticmethod
    def _splitUrls(raw_urls: str) -> List[str]:
        """Parse and deduplicate comma-separated endpoint base URLs."""
        return list(
            dict.fromkeys(
                u.strip() for u in str(raw_urls or "").split(",") if u.strip()
            )
        )

    @staticmethod
    def _sanitizeParamsForProvider(params: Dict[str, Any], model_id: str) -> None:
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

    @classmethod
    def _resolveTierSpecs(
        cls, environ: Mapping[str, str]
    ) -> Tuple[Dict[str, Tuple[str, List[str]]], List[str], List[str]]:
        """Compute per-tier model IDs and multi-runner URL expansion lists."""
        shared = cls._splitUrls(environ.get("COMPUTE_RUNNER_URLS", ""))
        med_exp = cls._splitUrls(environ.get("MEDIUM_RUNNER_URLS", ""))
        comp_exp = cls._splitUrls(environ.get("COMPLEX_RUNNER_URLS", ""))
        simp_id = str(environ.get("SIMPLE_MODEL_ID") or "")
        med_id = str(environ.get("MEDIUM_MODEL_ID") or "")
        comp_id = str(environ.get("COMPLEX_MODEL_ID") or "")
        local_pf = ("ollama_chat/", "ollama/", "openai/")
        ollama_pf = ("ollama_chat/", "ollama/")

        def pickUrls(explicit: List[str], mid: str) -> List[str]:
            if len(explicit) > 1:
                return explicit
            if not explicit and len(shared) > 1 and (not mid or mid.startswith(ollama_pf)):
                return shared
            return []

        specs = {
            "os.environ/SIMPLE_MODEL_API_BASE": (simp_id, []),
            "os.environ/MEDIUM_MODEL_API_BASE": (
                med_id,
                pickUrls(med_exp, med_id)
                if (not med_id or med_id.startswith(local_pf))
                else [],
            ),
            "os.environ/COMPLEX_MODEL_API_BASE": (
                comp_id,
                pickUrls(comp_exp, comp_id)
                if (not comp_id or comp_id.startswith(local_pf))
                else [],
            ),
        }
        return specs, med_exp, comp_exp

    @classmethod
    def expandComputeDeployments(
        cls, cfg: Mapping[str, Any], environ: Mapping[str, str]
    ) -> Dict[str, Any]:
        """Expand asymmetric tier runner URLs and sanitize provider params."""
        cloned = copy.deepcopy(dict(cfg))
        mesh_ip = str(environ.get("MESH_BIND_IP") or "").strip()
        local_mesh_url = (
            f"http://{mesh_ip}:11434"
            if mesh_ip and mesh_ip not in ("127.0.0.1", "0.0.0.0", "localhost")
            else ""
        )
        specs, med_exp, comp_exp = cls._resolveTierSpecs(environ)
        expanded: List[Dict[str, Any]] = []
        for entry in cloned.get("model_list") or []:
            params = entry.get("litellm_params") or {}
            api_base = str(params.get("api_base") or "")
            spec = specs.get(api_base)
            if spec is not None and len(spec[1]) > 1:
                t_model_id, urls = spec
                for url in urls:
                    item = copy.deepcopy(entry)
                    item["litellm_params"]["api_base"] = url
                    cls._sanitizeParamsForProvider(item["litellm_params"], t_model_id)
                    item.setdefault("model_info", {})[
                        "supports_function_calling"
                    ] = True
                    expanded.append(item)
                continue
            item = copy.deepcopy(entry)
            if spec is not None:
                t_model_id, _ = spec
                if t_model_id.startswith("openai/"):
                    if api_base == "os.environ/MEDIUM_MODEL_API_BASE" and len(med_exp) == 1:
                        item["litellm_params"]["api_base"] = med_exp[0]
                    elif api_base == "os.environ/COMPLEX_MODEL_API_BASE" and len(comp_exp) == 1:
                        item["litellm_params"]["api_base"] = comp_exp[0]
                cls._sanitizeParamsForProvider(item["litellm_params"], t_model_id)
            if local_mesh_url and api_base == "http://host.docker.internal:11434":
                item["litellm_params"]["api_base"] = local_mesh_url
            expanded.append(item)
        cloned["model_list"] = expanded
        return cloned

    @classmethod
    def _isRetainedCostKey(cls, model_key: str) -> bool:
        """Return True when model_key belongs in the compact cost catalog."""
        if model_key == "sample_spec":
            return True
        if model_key.startswith(cls.EXCLUDED_COST_PREFIXES):
            return False
        return model_key.startswith(cls.RETAINED_COST_PREFIXES)

    @classmethod
    def buildLocalTierCostEntries(
        cls, environ: Mapping[str, str]
    ) -> Dict[str, Dict[str, Any]]:
        """Build zero-cost local tier entries and active runner metadata."""
        zero_base = {
            "input_cost_per_token": 0.0,
            "output_cost_per_token": 0.0,
            "mode": "chat",
            "supports_function_calling": True,
        }
        static_specs = (
            ("judge-model", "ollama_chat", 16384, 1024, False),
            ("simple-model", "ollama_chat", 32768, 4096, False),
            ("medium-model", "openai", 65536, 8192, False),
            ("complex-model", "openai", 131072, 32768, True),
            ("litellm/complex-model", "openai", 131072, 32768, True),
            ("ollama/gemma4:e4b", "ollama_chat", 32768, 4096, False),
            ("ollama_chat/gemma4:e4b", "ollama_chat", 32768, 4096, False),
            ("gemma4:e4b", "ollama_chat", 32768, 4096, False),
            ("openai/deepseek-ai/DeepSeek-V4-Flash-0731", "openai", 131072, 32768, True),
            ("deepseek-ai/DeepSeek-V4-Flash-0731", "openai", 131072, 32768, True),
        )
        entries: Dict[str, Dict[str, Any]] = {}
        for key, prov, max_in, max_out, reasoning in static_specs:
            rec: Dict[str, Any] = {
                **zero_base,
                "litellm_provider": prov,
                "max_input_tokens": max_in,
                "max_output_tokens": max_out,
                "max_tokens": max_out,
            }
            if reasoning:
                rec["supports_reasoning"] = True
            entries[key] = rec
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

    @classmethod
    def buildFilteredCostMap(
        cls,
        raw_map: Optional[Mapping[str, Any]] = None,
        environ: Optional[Mapping[str, str]] = None,
        max_bytes: int = MAX_COST_MAP_BYTES,
    ) -> Dict[str, Dict[str, Any]]:
        """Filter LiteLLM backup pricing below 500 KB with local zero-cost tiers."""
        env = environ if environ is not None else os.environ
        source: Mapping[str, Any] = {}
        if raw_map is not None:
            source = raw_map
        else:
            try:
                from importlib.resources import files

                backup = files("litellm").joinpath(
                    "model_prices_and_context_window_backup.json"
                )
                loaded = json.loads(backup.read_text(encoding="utf-8"))
                if isinstance(loaded, Mapping):
                    source = loaded
            except Exception:
                source = {}

        filtered: Dict[str, Dict[str, Any]] = {}
        for key, val in source.items():
            if isinstance(val, Mapping) and cls._isRetainedCostKey(str(key)):
                entry = dict(val)
                entry.pop("aliases", None)
                filtered[str(key)] = entry
        for c_key, (in_c, out_c, max_in, max_out, mode) in cls.CLOUD_COST_DEFAULTS.items():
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
        local_entries = cls.buildLocalTierCostEntries(env)
        protected = (
            set(local_entries.keys())
            | set(cls.CLOUD_COST_DEFAULTS.keys())
            | {"sample_spec"}
        )
        filtered.update(local_entries)
        removable = sorted((k for k in filtered if k not in protected), reverse=True)
        while removable and len(json.dumps(filtered, indent=2).encode("utf-8")) > max_bytes:
            filtered.pop(removable.pop(0), None)
        return filtered

    @classmethod
    def writeFilteredCostMap(
        cls,
        output_path: str | Path,
        environ: Optional[Mapping[str, str]] = None,
        raw_map: Optional[Mapping[str, Any]] = None,
        max_bytes: int = MAX_COST_MAP_BYTES,
    ) -> Path:
        """Compile and persist deterministic <500 KB model_cost_map.json."""
        dest = Path(output_path).expanduser().resolve()
        filtered = cls.buildFilteredCostMap(
            raw_map=raw_map, environ=environ, max_bytes=max_bytes
        )
        rendered = json.dumps(filtered, indent=2, sort_keys=True) + "\n"
        encoded = rendered.encode("utf-8")
        if len(encoded) > max_bytes:
            raise ValueError(
                f"Filtered cost map exceeded {max_bytes}B ({len(encoded)}B)."
            )
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.is_file() or dest.read_text(encoding="utf-8") != rendered:
            dest.write_text(rendered, encoding="utf-8")
        return dest

    @classmethod
    def applyFilteredCostMap(
        cls,
        environ: Mapping[str, str],
        litellm_mod: Optional[Any] = None,
        cost_map_cls: Optional[Any] = None,
        invalidate_fn: Optional[Callable[[], Any]] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """Bind filtered cost map into litellm.model_cost and reload hooks."""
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
            {**loaded, **cls.buildLocalTierCostEntries(environ)}
            if loaded is not None
            else cls.buildFilteredCostMap(None, environ)
        )
        if litellm_mod is not None:
            litellm_mod.model_cost = copy.deepcopy(filtered)
        if cost_map_cls is not None:
            cost_map_cls.load_local_model_cost_map = staticmethod(
                lambda _m=filtered: copy.deepcopy(_m)
            )
            cost_map_cls._backup_model_count = len(filtered)
        if invalidate_fn is not None:
            try:
                invalidate_fn()
            except Exception:
                pass
        return filtered

    @classmethod
    def prepareRuntimeArgs(
        cls,
        argv: Sequence[str],
        environ: Mapping[str, str],
        runtime_cfg_path: str | Path = "/tmp/litellm_runtime_config.yaml",
    ) -> List[str]:
        """Handle --write-cost-map CLI or write expanded runtime proxy config."""
        args = list(argv)
        if "--write-cost-map" in args:
            flag_idx = args.index("--write-cost-map")
            if flag_idx + 1 >= len(args):
                raise ValueError("--write-cost-map requires an output file path.")
            cls.writeFilteredCostMap(args[flag_idx + 1], environ=environ)
            raise SystemExit(0)
        rt_path = Path(runtime_cfg_path)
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
            expanded = cls.expandComputeDeployments(loaded, environ)
            if expanded != loaded:
                rt_path.write_text(
                    yaml.safe_dump(expanded, sort_keys=False), encoding="utf-8"
                )
                if inline:
                    args[idx] = f"--config={rt_path}"
                else:
                    args[idx + 1] = str(rt_path)
            break
        return args

    @classmethod
    def installRuntimeHooks(
        cls,
        environ: Mapping[str, str],
        litellm_mod: Optional[Any] = None,
        encoder_cls: Optional[Any] = None,
        logger_base: type = object,
        tool_call_cls: Optional[Any] = None,
        function_cls: Optional[Any] = None,
        cost_map_cls: Optional[Any] = None,
        invalidate_fn: Optional[Callable[[], Any]] = None,
    ) -> Dict[str, Any]:
        """Explicitly attach chunked encoder, cost map, local models, and hook."""
        if encoder_cls is not None:
            encoder_cls.encode_queries = lambda s, docs, **kw: cls.chunkedEncodeQueries(
                s, docs, environ=environ, **kw
            )
        filtered = cls.applyFilteredCostMap(
            environ,
            litellm_mod=litellm_mod,
            cost_map_cls=cost_map_cls,
            invalidate_fn=invalidate_fn,
        )
        interceptor_cls = cls.buildInterceptorClass(
            base_cls=logger_base,
            tool_call_cls=tool_call_cls,
            function_cls=function_cls,
        )
        registered: List[str] = []
        if litellm_mod is not None:
            candidates = {
                "ollama_chat/gemma4:e4b",
                str(environ.get("SIMPLE_MODEL_ID") or "").strip(),
                str(environ.get("MEDIUM_MODEL_ID") or "").strip(),
                str(environ.get("COMPLEX_MODEL_ID") or "").strip(),
            }
            reg: Dict[str, Dict[str, Any]] = {}
            for mid in candidates:
                if mid.startswith(("ollama_chat/", "openai/")):
                    prov = "openai" if mid.startswith("openai/") else "ollama_chat"
                    reg[mid] = {
                        "litellm_provider": prov,
                        "mode": "chat",
                        "input_cost_per_token": 0.0,
                        "output_cost_per_token": 0.0,
                        "supports_function_calling": True,
                    }
            if reg and hasattr(litellm_mod, "register_model"):
                try:
                    litellm_mod.register_model(reg)
                    registered = sorted(reg.keys())
                except Exception:
                    pass
            existing = list(getattr(litellm_mod, "callbacks", None) or [])
            if not any(type(cb).__name__ == "ToolCallInterceptor" for cb in existing):
                existing.append(interceptor_cls())
            litellm_mod.callbacks = existing
        return {
            "cost_map_count": len(filtered),
            "registered_models": registered,
            "interceptor_cls": interceptor_cls,
        }
