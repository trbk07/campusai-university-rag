"""Configuration-driven construction of the LLM foundation."""

from __future__ import annotations

import ast
import json
import math
import os
import re
import urllib.parse
from pathlib import Path
from typing import Any

from .cache import SQLiteLLMCache
from .client import GeminiClient, LLMClient, OpenAICompatibleClient
from .rate_limiter import RateLimiter
from .quota import QuotaGovernor, QuotaPolicy
from .quota_store import RemoteKVQuotaStore, build_quota_store_from_env, is_ephemeral_host_required


def _scalar(value: str) -> Any:
    """Parse common YAML scalar forms for the no-dependency fallback parser."""

    value = value.strip()
    if not value:
        return None
    if value.lower() in {"null", "~"}:
        return None
    if value.lower() in {"true", "false"}:
        return value.lower() == "true"
    if value[0:1] in {"'", '"'}:
        try:
            return ast.literal_eval(value)
        except (SyntaxError, ValueError) as error:
            raise ValueError(f"invalid quoted YAML value: {value}") from error
    if value[0:1] in {"[", "{"}:
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            try:
                return ast.literal_eval(value)
            except (SyntaxError, ValueError) as error:
                raise ValueError(f"invalid YAML collection: {value}") from error
    if re.fullmatch(r"[-+]?\d+", value):
        return int(value)
    if re.fullmatch(r"[-+]?(?:\d+\.\d*|\d*\.\d+)(?:[eE][-+]?\d+)?", value):
        return float(value)
    return value


def _remove_inline_comment(value: str) -> str:
    """Remove a YAML comment outside a quoted scalar."""

    quote: str | None = None
    escaped = False
    for index, character in enumerate(value):
        if escaped:
            escaped = False
        elif character == "\\" and quote == '"':
            escaped = True
        elif character in {"'", '"'}:
            quote = None if quote == character else character if quote is None else quote
        elif character == "#" and quote is None and (index == 0 or value[index - 1].isspace()):
            return value[:index].rstrip()
    return value.rstrip()


def _fallback_yaml(text: str) -> dict[str, Any]:
    """Parse the small nested mapping subset used by project configuration."""

    root: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = [(-1, root)]
    for line_number, raw in enumerate(text.splitlines(), start=1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise ValueError(f"tabs are not supported in YAML indentation (line {line_number})")
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        content = raw[indent:]
        if ":" not in content:
            raise ValueError(f"expected key: value (line {line_number})")
        key, raw_value = content.split(":", 1)
        key = key.strip().strip("'\"")
        if not key:
            raise ValueError(f"empty YAML key (line {line_number})")
        value_text = _remove_inline_comment(raw_value).strip()
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if key in parent:
            raise ValueError(f"duplicate YAML key {key!r} (line {line_number})")
        if value_text:
            parent[key] = _scalar(value_text)
        else:
            child: dict[str, Any] = {}
            parent[key] = child
            stack.append((indent, child))
    return root


def _read_config(path: str | Path) -> dict[str, Any]:
    """Read YAML with PyYAML when installed and a strict fallback otherwise."""

    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError as error:
        raise ValueError(f"cannot read LLM config {path!s}: {error}") from error
    try:
        import yaml  # type: ignore[import-not-found]
    except ImportError:
        result = _fallback_yaml(text)
    else:
        try:
            result = yaml.safe_load(text)
        except yaml.YAMLError as error:
            raise ValueError(f"invalid YAML config: {error}") from error
    if not isinstance(result, dict):
        raise ValueError("LLM config root must be a mapping")
    return result


def _integer(config: dict[str, Any], name: str, default: int, *, minimum: int) -> int:
    value = config.get(name, default)
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer")
    try:
        parsed = int(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} must be an integer") from error
    if parsed < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    return parsed


def _endpoint(value: str, name: str = "endpoint") -> str:
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"{name} must be an absolute HTTP(S) URL")
    return value


def create_llm(
    config_path: str | Path = "configs/default.yaml",
    environ: dict[str, str] | None = None,
    *, state_root: str | Path | None = None,
) -> LLMClient:
    """Build a configured client; credentials are read only from the environment."""

    env = os.environ if environ is None else environ
    def state_path(value):
        if state_root is None or value == ':memory:' or Path(value).is_absolute():
            return value
        return str(Path(state_root) / value)
    document = _read_config(config_path)
    config = document.get("llm")
    if not isinstance(config, dict):
        raise ValueError("config must contain an llm mapping")

    provider = str(config.get("provider", "gemini")).strip().lower()
    if provider not in {"gemini", "openai", "openai-compatible", "groq"}:
        raise ValueError(f"unsupported LLM provider: {provider}")
    model = str(config.get("model", "")).strip()
    if not model:
        raise ValueError("llm.model is required")

    default_key_name = {
        "gemini": "GEMINI_API_KEY",
        "groq": "GROQ_API_KEY",
        "openai": "OPENAI_API_KEY",
        "openai-compatible": "OPENAI_API_KEY",
    }[provider]
    key_name = str(config.get("api_key_env", default_key_name)).strip()
    if not key_name or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key_name):
        raise ValueError("llm.api_key_env must be an environment variable name")
    api_key = env.get(key_name)
    if not api_key:
        raise ValueError(f"missing required environment variable: {key_name}")

    timeout = _integer(config, "timeout_seconds", 60, minimum=1)
    requests_per_minute = _integer(config, "requests_per_minute", 60, minimum=0)
    max_retries = _integer(config, "max_retries", 3, minimum=0)
    retry_only_503 = config.get("retry_only_503", False)
    if type(retry_only_503) is not bool or (retry_only_503 and max_retries not in (0, 1)):
        raise ValueError("retry_only_503 requires a boolean and at most one retry")
    retry_min_wait = config.get("retry_min_wait_seconds", 30.0)
    retry_max_wait = config.get("retry_max_wait_seconds", 60.0)
    if (not isinstance(retry_min_wait, (int, float)) or isinstance(retry_min_wait, bool)
            or not isinstance(retry_max_wait, (int, float)) or isinstance(retry_max_wait, bool)
            or not math.isfinite(retry_min_wait) or not math.isfinite(retry_max_wait)
            or retry_min_wait < 0 or retry_max_wait < retry_min_wait):
        raise ValueError("503 retry wait bounds must be finite, non-negative, and ordered")
    cache_path = str(config.get("cache_path", "data/cache/llm_cache.sqlite")).strip()
    if not cache_path:
        raise ValueError("llm.cache_path cannot be empty")
    cache_path = state_path(cache_path)
    overload_path = config.get("overload_circuit_path")
    if overload_path is not None and (provider != "gemini" or not isinstance(overload_path, str)
                                     or not overload_path.strip() or max_retries != 0):
        raise ValueError("overload_circuit_path requires Gemini, a nonempty path and max_retries=0")
    if overload_path is not None:
        overload_path = state_path(overload_path)

    project_keys = config.get('api_key_envs')
    quota_failover = config.get('project_quota_failover', False)
    if type(quota_failover) is not bool or (quota_failover and not project_keys):
        raise ValueError('project_quota_failover requires explicit independent project routing')
    overload_failover = config.get('project_overload_failover', False)
    if type(overload_failover) is not bool or (overload_failover and not project_keys):
        raise ValueError('project_overload_failover requires explicit independent project routing')
    timeout_failover = config.get('project_timeout_failover', False)
    if type(timeout_failover) is not bool or (timeout_failover and not project_keys):
        raise ValueError('project_timeout_failover requires explicit independent project routing')
    failover_window = config.get('project_failover_window_seconds', 10.0)
    if (isinstance(failover_window, bool) or not isinstance(failover_window, (int, float))
            or not math.isfinite(failover_window) or not 0 < failover_window <= 30):
        raise ValueError('project_failover_window_seconds must be finite and between 0 and 30')
    independent_projects = config.get('independent_projects', False)
    credentials = None
    if 'api_key_envs' in config or 'independent_projects' in config:
        if (provider != 'gemini' or independent_projects is not True
                or not isinstance(project_keys, list) or not 2 <= len(project_keys) <= 16
                or any(not isinstance(name, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,63}', name)
                       for name in project_keys)
                or len(set(project_keys)) != len(project_keys) or project_keys[0] != key_name
                or max_retries != 0 or not overload_path or not isinstance(config.get('quota'), dict)):
            raise ValueError('independent project routing requires explicit consent, distinct key names, durable quota and no retries')
        credentials = [(name, env.get(name)) for name in project_keys]
        values = [value for _, value in credentials]
        if (any(not isinstance(value, str) or not value or value.strip() != value for value in values)
                or len(set(values)) != len(values)):
            raise ValueError('independent project credentials must be present and distinct')
        expected = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
        if config.get('endpoint', expected) != expected or not re.fullmatch(r'gemini-[A-Za-z0-9._-]+', model):
            raise ValueError('independent projects require the configured official Gemini endpoint')

    generation_config = config.get("generation_config", {})
    if not isinstance(generation_config, dict):
        raise ValueError("llm.generation_config must be a JSON object")
    try:
        json.dumps(generation_config, allow_nan=False)
    except (TypeError, ValueError):
        raise ValueError("llm.generation_config must contain finite JSON values") from None
    if provider != "gemini" and generation_config:
        raise ValueError("llm.generation_config is only supported for Gemini")

    json_mode = config.get('json_mode', 'native')
    if json_mode not in {'native', 'prompt'} or (provider != 'gemini' and json_mode != 'native'):
        raise ValueError('llm.json_mode must be native or prompt for Gemini')
    response_format_mode = config.get('response_format_mode', 'json_object')
    if (not isinstance(response_format_mode, str) or response_format_mode not in {'json_object', 'json_schema'}
            or provider == 'gemini' and 'response_format_mode' in config):
        raise ValueError('response_format_mode requires an OpenAI-compatible provider and json_object/json_schema')
    default_system_prompt = config.get('default_system_prompt')
    if ('default_system_prompt' in config and (provider == 'gemini'
            or not isinstance(default_system_prompt, str) or not default_system_prompt.strip()
            or len(default_system_prompt) > 4000)):
        raise ValueError('default_system_prompt requires nonempty bounded text and an OpenAI-compatible provider')
    allow_pdf_scope = config.get('allow_pdf_scope', False)
    if type(allow_pdf_scope) is not bool or (allow_pdf_scope and provider != 'gemini'):
        raise ValueError('llm.allow_pdf_scope requires a boolean and Gemini')

    remote_quota_store = None
    if provider == "gemini" and (
        (env.get("QUOTA_STORE_URL") or "").strip()
        or (env.get("QUOTA_STORE_TOKEN") or "").strip()
        or is_ephemeral_host_required(env)
    ):
        configured_store = build_quota_store_from_env(env)
        if isinstance(configured_store, RemoteKVQuotaStore):
            remote_quota_store = configured_store

    governor = None
    quota = config.get('quota')
    if quota is not None:
        fields = {'state_path', 'scope', 'input_tokens_per_minute', 'requests_per_day',
                  'total_tokens_per_day', 'max_in_flight', 'max_wait_seconds'}
        if (provider != 'gemini' or max_retries != 0 or not isinstance(quota, dict)
                or set(quota) - fields or not {'state_path', 'scope'} <= quota.keys()):
            raise ValueError('llm.quota requires Gemini, max_retries=0 and explicit state_path/scope')
        output = generation_config.get('maxOutputTokens')
        if type(output) is not int or output < 1 or type(config.get('requests_per_minute', 60)) is not int:
            raise ValueError('llm.quota requires integer requests_per_minute and positive maxOutputTokens')
        policy = QuotaPolicy(requests_per_minute,
            quota.get('input_tokens_per_minute'), quota.get('requests_per_day'),
            quota.get('total_tokens_per_day'), quota.get('max_in_flight', 1))
        governor = QuotaGovernor(
            None if remote_quota_store is not None else state_path(quota['state_path']),
            quota['scope'],
            policy,
            max_wait_seconds=quota.get('max_wait_seconds', 2),
            store=remote_quota_store,
        )

    cache = SQLiteLLMCache(cache_path)
    limiter = RateLimiter(requests_per_minute)
    common = {
        "cache": cache,
        "limiter": limiter,
        "timeout": timeout,
        "max_retries": max_retries,
        "retry_only_503": retry_only_503,
        "retry_min_wait_seconds": retry_min_wait,
        "retry_max_wait_seconds": retry_max_wait,
    }
    if provider == "gemini":
        overload_cooldown = _integer(config, "overload_cooldown_seconds", 60, minimum=1)
        if overload_cooldown > 300:
            raise ValueError("overload_cooldown_seconds must be <= 300")
        auto_pool_names = config.get("auto_pool_env_keys")
        if credentials is None and isinstance(auto_pool_names, list) and overload_path and isinstance(quota, dict) and max_retries == 0:
            discovered = []
            seen_vals: set[str] = set()
            for kname in auto_pool_names:
                if isinstance(kname, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", kname):
                    val = (env.get(kname) or "").strip()
                    if val and val == env.get(kname) and val not in seen_vals:
                        seen_vals.add(val)
                        discovered.append((kname, val))
            if len(discovered) >= 2:
                credentials = discovered
                quota_failover = True
                overload_failover = True
                timeout_failover = True

        gemini_options = dict(common)
        gemini_options["overload_cooldown_seconds"] = overload_cooldown
        if credentials is not None:
            from .project_router import GeminiProjectRouter
            gemini_options['project_router'] = GeminiProjectRouter(
                credentials, health_path=overload_path, model=model)
            gemini_options['project_quota_failover'] = quota_failover
            gemini_options['project_overload_failover'] = overload_failover
            gemini_options['project_timeout_failover'] = timeout_failover
            gemini_options['project_failover_window_seconds'] = failover_window
        if governor is not None:
            gemini_options['quota_governor'] = governor
        if overload_path:
            if remote_quota_store is not None:
                gemini_options["overload_circuit_store"] = remote_quota_store
            else:
                gemini_options["overload_circuit_path"] = overload_path
        if config.get("endpoint"):
            gemini_options["endpoint"] = _endpoint(str(config["endpoint"]), "endpoint")
        multi = str(env.get('CAMPUSAI_MULTI_PROVIDER', '')).lower()
        if multi not in {'','true','false'}:
            raise ValueError('CAMPUSAI_MULTI_PROVIDER must be true or false')
        enabled = multi == 'true' or multi != 'false' and any(env.get(name) for name in ('GROQ_API_KEY','OPENROUTER_API_KEY'))
        if enabled:
            gemini_options['max_retries']=0
            for name in ('project_quota_failover','project_overload_failover','project_timeout_failover'):
                gemini_options[name]=False
        fb_clients: list[GeminiClient] = []
        raw_fallbacks = config.get("fallback_models")
        if not enabled and not config.get("endpoint") and isinstance(raw_fallbacks, list):
            for fb_model_raw in raw_fallbacks:
                fb_model = str(fb_model_raw or "").strip()
                if not fb_model or fb_model == model or not re.fullmatch(r"gemini-[A-Za-z0-9._-]+", fb_model):
                    continue
                fb_opts = {
                    "cache": SQLiteLLMCache(":memory:"),
                    "limiter": RateLimiter(requests_per_minute),
                    "timeout": timeout,
                    "max_retries": max_retries,
                    "retry_only_503": retry_only_503,
                    "retry_min_wait_seconds": retry_min_wait,
                    "retry_max_wait_seconds": retry_max_wait,
                    "overload_cooldown_seconds": overload_cooldown,
                }
                if credentials is not None:
                    from .project_router import GeminiProjectRouter
                    fb_opts["project_router"] = GeminiProjectRouter(
                        credentials, health_path=overload_path, model=fb_model
                    )
                    fb_opts["project_quota_failover"] = quota_failover
                    fb_opts["project_overload_failover"] = overload_failover
                    fb_opts["project_timeout_failover"] = timeout_failover
                    fb_opts["project_failover_window_seconds"] = failover_window
                if quota is not None:
                    fb_policy = QuotaPolicy(
                        requests_per_minute,
                        quota.get("input_tokens_per_minute"),
                        quota.get("requests_per_day"),
                        quota.get("total_tokens_per_day"),
                        quota.get("max_in_flight", 1),
                    )
                    fb_scope = f"{quota['scope']}:fallback:{fb_model}"[:200]
                    fb_state = None if remote_quota_store is not None else state_path(f"{quota['state_path']}.{fb_model}")
                    fb_opts["quota_governor"] = QuotaGovernor(
                        fb_state,
                        fb_scope,
                        fb_policy,
                        max_wait_seconds=quota.get("max_wait_seconds", 2),
                        store=remote_quota_store,
                    )
                if overload_path:
                    if remote_quota_store is not None:
                        fb_opts["overload_circuit_store"] = remote_quota_store
                    else:
                        fb_opts["overload_circuit_path"] = overload_path
                fb_clients.append(
                    GeminiClient(
                        api_key,
                        model=fb_model,
                        generation_config=generation_config,
                        json_mode=json_mode,
                        allow_pdf_scope=False,
                        **fb_opts,
                    )
                )
        if fb_clients:
            gemini_options["fallback_clients"] = fb_clients
        gemini = GeminiClient(api_key, model=model, generation_config=generation_config,
                              json_mode=json_mode, allow_pdf_scope=allow_pdf_scope, **gemini_options)
        if enabled:
            from .smart_router import SmartAIRouter
            return SmartAIRouter(gemini,env,state_root or env.get('CAMPUSAI_STATE_ROOT') or Path(config_path).resolve().parent.parent)
        return gemini

    endpoint = str(
        config.get("endpoint")
        or env.get("LLM_ENDPOINT")
        or "https://api.groq.com/openai/v1/chat/completions"
    ).strip()
    return OpenAICompatibleClient(
        _endpoint(endpoint), api_key, model, response_format_mode=response_format_mode,
        default_system_prompt=default_system_prompt, **common
    )


build_llm_client = create_llm

__all__ = ["create_llm", "build_llm_client"]
