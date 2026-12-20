"""
LLM Adapter - Unified interface for DashScope, OpenAI-compatible, and MiniMax text APIs.

Supports:
  - dashscope (default): Alibaba Cloud DashScope via OpenAI-compatible endpoint
  - openai: Any OpenAI-compatible API (OpenAI, DeepSeek, Ollama, etc.)
  - minimax: MiniMax text models (MiniMax-M* IDs) via the OpenAI-compatible endpoint

Configuration via environment variables:
  LLM_PROVIDER=dashscope|openai
  DASHSCOPE_API_KEY=...
  OPENAI_API_KEY=...
  OPENAI_BASE_URL=https://api.openai.com/v1
  OPENAI_MODEL=gpt-4o
  MINIMAX_API_KEY=...
  MINIMAX_BASE_URL=https://api.minimaxi.com
"""
import os
import logging
import math
import re
import uuid
from dataclasses import dataclass
from types import MappingProxyType
from typing import Dict, List, Optional, Any, Mapping

from ...utils.endpoints import get_provider_base_url
from ...core.token_usage import record_token_usage
from ...core.provider_credentials import current_provider_credential, current_provider_credential_bindings
from ...core.compute_billing import current_compute_billing

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LLMChatResult:
    content: str
    requested_model: str
    provider_model: Optional[str]
    prompt_tokens: Optional[int]
    completion_tokens: Optional[int]
    total_tokens: Optional[int]


class LLMAdapter:
    """Unified LLM call interface supporting DashScope and OpenAI-compatible APIs."""

    def __init__(self, *, env: Mapping[str, str] | None = None):
        # Explicit app configuration is captured before lazy client creation.
        # Only standalone callers retain process-environment compatibility.
        self._env = os.environ if env is None else MappingProxyType(dict(env))
        self.provider = self._env.get("LLM_PROVIDER", "dashscope").lower()
        self._client = None
        self._minimax_clients: Dict[str, Any] = {}
        logger.info(f"LLM Adapter initialized with provider: {self.provider}")

    @staticmethod
    def _credential_provider(provider: str) -> str:
        return provider if provider in {"openai", "minimax"} else "dashscope"

    def _provider_configured(self, provider: str) -> bool:
        credential = current_provider_credential(self._credential_provider(provider))
        billing = current_compute_billing() or {}
        if billing.get("mode") == "byok":
            return bool(credential and credential.get("secret"))
        env_key = {
            "openai": "OPENAI_API_KEY",
            "minimax": "MINIMAX_API_KEY",
        }.get(provider, "DASHSCOPE_API_KEY")
        return bool((credential or {}).get("secret") or self._env.get(env_key))

    def _byok_minimax_default_available(self) -> bool:
        """In BYOK, MiniMax can satisfy model-less default calls when the env provider isn't enabled."""
        billing = current_compute_billing() or {}
        return billing.get("mode") == "byok" and self._provider_configured("minimax")

    @property
    def is_configured(self) -> bool:
        return self._provider_configured(self.provider) or self._byok_minimax_default_available()

    _MINIMAX_MODEL_ALIASES = {
        "minimax-m4": "MiniMax-M4",
        "minimax-m4-highspeed": "MiniMax-M4-Highspeed",
        "minimax-m3.1-flash": "MiniMax-M3.1-Flash",
        "minimax-m3": "MiniMax-M3",
        # MiniMax 平台托管的第三方模型：DeepSeek V4.1 Flash 1214（1M 上下文）。
        "deepseek-flash": "DeepSeek-Flash",
        "deepseek-v4.1-flash-1214": "DeepSeek-Flash",
        "deepseek-v4-1-flash-1214": "DeepSeek-Flash",
    }

    @classmethod
    def is_minimax_model(cls, model: Optional[str]) -> bool:
        normalized = (model or "").strip().lower()
        if normalized.startswith("minimax/"):
            normalized = normalized.split("/", 1)[1].strip()
        return normalized.startswith("minimax-") or normalized in cls._MINIMAX_MODEL_ALIASES

    @classmethod
    def normalize_model(cls, model: str) -> str:
        """Normalize provider-prefixed model IDs before routing or pricing."""
        raw = (model or "").strip()
        if raw.lower().startswith("minimax/"):
            raw = raw.split("/", 1)[1].strip()
        lowered = raw.lower()
        if lowered in cls._MINIMAX_MODEL_ALIASES:
            return cls._MINIMAX_MODEL_ALIASES[lowered]
        if lowered.startswith("minimax-"):
            return "MiniMax-" + raw[len("minimax-"):]
        return raw

    def is_model_configured(self, model: Optional[str]) -> bool:
        if self.is_minimax_model(model):
            return self._provider_configured("minimax")
        return self._provider_configured(self.provider)

    def missing_credential_detail(self, model: Optional[str] = None) -> str:
        """Explain how to fix missing provider credentials for the selected model."""
        wants_minimax = bool(model and self.is_minimax_model(model))
        billing = current_compute_billing() or {}
        billing_mode = billing.get("mode")
        if wants_minimax:
            if billing_mode == "byok":
                credentials = current_provider_credential_bindings()
                selected_providers = [str(item.get("provider")) for item in credentials if item.get("provider")]
                selected_provider = "、".join(selected_providers)
                if credentials and selected_provider and "minimax" not in selected_providers:
                    return (
                        f"当前算力来源为个人凭证（BYOK，{selected_provider}），所选 MiniMax 模型需要 MiniMax 个人凭证；"
                        "请在「算力中心 → 算力与凭证」启用 MiniMax 凭证，或切换为平台积分后重试。"
                    )
                return (
                    "当前算力来源为个人凭证（BYOK），所选 MiniMax 模型需要有效的 MiniMax 个人凭证；"
                    "请在「算力中心 → 算力与凭证」启用 MiniMax 凭证，或切换为平台积分后重试。"
                )
            return "平台未配置 MiniMax API Key（MINIMAX_API_KEY）；请管理员在管理后台「供应商凭证（平台）」配置 MiniMax Key。"
        if billing_mode == "byok":
            credentials = current_provider_credential_bindings()
            expected_provider = self._credential_provider(self.provider)
            selected_providers = [str(item.get("provider")) for item in credentials if item.get("provider")]
            selected_provider = "、".join(selected_providers)
            model_label = (model or "").strip() or "所选模型"
            if credentials and selected_provider and expected_provider not in selected_providers:
                return (
                    f"当前算力来源为个人凭证（BYOK，{selected_provider}），与{model_label}所需供应商 {expected_provider} 不匹配；"
                    "请在「算力中心 → 算力与凭证」启用对应凭证，或切换为平台积分后重试。"
                )
            return (
                f"当前算力来源为个人凭证（BYOK），{model_label}需要对应的有效个人凭证；"
                "请在「算力中心 → 算力与凭证」重新启用凭证，或切换为平台积分后重试。"
            )
        if self.provider == "openai":
            return "平台未配置 OpenAI API Key（OPENAI_API_KEY）；请管理员在管理后台「供应商凭证（平台）」配置 OpenAI Key。"
        return (
            "平台未配置 DashScope API Key（DASHSCOPE_API_KEY）；请管理员在管理后台「供应商凭证（平台）」"
            "配置 DashScope Key，或选择已配置凭证的 MiniMax 模型后重试。"
        )

    def _get_client(self):
        """Never cache a request-bound credential on the shared adapter."""
        if not self._provider_configured(self.provider):
            raise RuntimeError("LLM provider credentials are not configured for the selected provider")
        credential = current_provider_credential(self._credential_provider(self.provider))
        if credential or self._client is None:
            try:
                from openai import OpenAI
            except ImportError:
                raise RuntimeError("openai package not installed. Run: pip install openai>=1.0.0")
            if self.provider == "openai":
                client = OpenAI(
                    api_key=(credential or {}).get("secret") or self._env.get("OPENAI_API_KEY"),
                    base_url=self._env.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
                )
            else:
                client = OpenAI(
                    api_key=(credential or {}).get("secret") or self._env.get("DASHSCOPE_API_KEY"),
                    base_url=f"{get_provider_base_url('DASHSCOPE', env=self._env)}/compatible-mode/v1",
                )
            if credential:
                return client
            self._client = client
        return self._client

    def _minimax_base_urls(self, api_key: str, model: Optional[str] = None) -> List[str]:
        configured = (self._env.get("MINIMAX_BASE_URL", "") or "").strip().rstrip("/")
        if configured:
            return [configured if configured.endswith("/v1") else f"{configured}/v1"]
        if model and self.normalize_model(model) == "DeepSeek-Flash":
            # 第三方托管模型优先走当前官方 OpenAI 兼容端点。
            bases = ["https://api.minimaxi.com", "https://api.minimax.io", "https://api.minimaxi.chat"]
        elif api_key.startswith("sk-cp-"):
            bases = ["https://api.minimaxi.com", "https://api.minimax.io"]
        else:
            bases = ["https://api.minimaxi.chat", "https://api.minimaxi.com", "https://api.minimax.io"]
        return [f"{base}/v1" for base in bases]

    def _get_minimax_client(self, api_key: str, base_url: str, credential: dict[str, Any] | None):
        """Never cache a request-bound BYOK credential on the shared adapter."""
        try:
            from openai import OpenAI
        except ImportError:
            raise RuntimeError("openai package not installed. Run: pip install openai>=1.0.0")
        if credential:
            return OpenAI(api_key=api_key, base_url=base_url)
        client = self._minimax_clients.get(base_url)
        if client is None:
            client = OpenAI(api_key=api_key, base_url=base_url)
            self._minimax_clients[base_url] = client
        return client

    def _chat_minimax(
        self,
        model: str,
        messages: List[Dict[str, str]],
        response_format: Optional[Dict[str, str]],
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
        enable_thinking: Optional[bool] = None,
    ) -> str:
        if not self._provider_configured("minimax"):
            raise RuntimeError("MiniMax provider credentials are not configured for the selected provider")
        credential = current_provider_credential("minimax")
        api_key = (credential or {}).get("secret") or self._env.get("MINIMAX_API_KEY", "")
        if not api_key:
            raise RuntimeError("MiniMax API Key 未配置，请先在设置中配置 MINIMAX_API_KEY。")
        api_model = self.normalize_model(model)
        base_urls = self._minimax_base_urls(api_key, api_model)
        last_error: Optional[RuntimeError] = None
        for index, base_url in enumerate(base_urls):
            client = self._get_minimax_client(api_key, base_url, credential)
            try:
                return self._chat_once(
                    client,
                    api_model,
                    messages,
                    response_format,
                    timeout=timeout,
                    max_retries=max_retries,
                    enable_thinking=enable_thinking,
                    provider="minimax",
                )
            except RuntimeError as exc:
                last_error = exc
                status = getattr(exc.__cause__, "status_code", None)
                if status in (401, 403, 404) and index < len(base_urls) - 1:
                    logger.warning("MiniMax endpoint %s unavailable; trying fallback endpoint", base_url)
                    continue
                raise
        raise last_error if last_error else RuntimeError("MiniMax: no endpoints available")

    # DashScope qwen 系列：首选 qwen3.7-plus（最新），不可用时回退到 qwen3.6-plus，
    # 最终回退到 qwen-plus alias（始终指向最新稳定通用版）。
    # 维护 fallback chain 而不是硬写一个名字，避免新版本上下线时整条 LLM 链断掉。
    _DASHSCOPE_MODEL_FALLBACK_CHAIN = ["qwen3.7-plus", "qwen3.6-plus", "qwen-plus"]

    def _default_model_for(self, provider: str) -> str:
        if provider == "openai":
            return self._env.get("OPENAI_MODEL", "gpt-4o")
        if provider == "minimax":
            return "MiniMax-M4"
        return self._DASHSCOPE_MODEL_FALLBACK_CHAIN[0]

    def _get_default_model(self) -> str:
        if self._provider_configured(self.provider):
            return self._default_model_for(self.provider)
        if self._byok_minimax_default_available():
            return self._default_model_for("minimax")
        return self._default_model_for(self.provider)

    def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        response_format: Optional[Dict[str, str]] = None,
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
        enable_thinking: Optional[bool] = None,
    ) -> str:
        """
        Send a chat completion request and return the response content.

        Args:
            messages: List of {"role": ..., "content": ...} dicts
            model: Model name override (uses provider default if None)
            response_format: Optional {"type": "json_object"} constraint
            timeout: Optional provider request timeout. Existing callers keep SDK defaults.
            max_retries: Optional provider retry count. Existing callers keep SDK defaults.
            enable_thinking: Optional reasoning control for hybrid models. Defaults to False on DashScope.

        Returns:
            The assistant's response content as a string.

        Raises:
            RuntimeError: If the API call fails.
        """
        requested_model = (model or "").strip()
        effective_model = requested_model or self._get_default_model()
        if self.is_minimax_model(effective_model):
            return self._chat_minimax(
                effective_model,
                messages,
                response_format,
                timeout=timeout,
                max_retries=max_retries,
                enable_thinking=enable_thinking,
            )

        client = self._get_client()

        # 显式 model override 路径：单次尝试，失败就抛。
        if requested_model:
            return self._chat_once(client, requested_model, messages, response_format, timeout=timeout, max_retries=max_retries, enable_thinking=enable_thinking)

        # Provider 默认路径：DashScope 走 fallback chain，OpenAI 单次尝试。
        if self.provider == "openai":
            return self._chat_once(
                client,
                self._get_default_model(),
                messages,
                response_format,
                timeout=timeout,
                max_retries=max_retries,
                enable_thinking=enable_thinking,
            )

        last_err: Optional[Exception] = None
        for idx, candidate in enumerate(self._DASHSCOPE_MODEL_FALLBACK_CHAIN):
            try:
                return self._chat_once(
                    client,
                    candidate,
                    messages,
                    response_format,
                    timeout=timeout,
                    max_retries=max_retries,
                    enable_thinking=enable_thinking,
                )
            except RuntimeError as e:
                # 仅在 "模型不存在 / 不可用" 类错误时回退；其他错误（鉴权、限流、网络）
                # 直接抛，不浪费第二次重试。判定关键字宽松匹配 DashScope 文案。
                msg = str(e).lower()
                is_model_unavailable = any(k in msg for k in (
                    "model not found", "invalidmodel", "model_not_found",
                    "no such model", "not supported", "modelnotfound", "404",
                ))
                last_err = e
                if is_model_unavailable and idx < len(self._DASHSCOPE_MODEL_FALLBACK_CHAIN) - 1:
                    next_candidate = self._DASHSCOPE_MODEL_FALLBACK_CHAIN[idx + 1]
                    logger.warning(
                        "DashScope model %s unavailable (%s); falling back to %s",
                        candidate, e, next_candidate,
                    )
                    continue
                raise
        # 理论上不可达（最后一次失败已 raise），保留兜底
        raise last_err if last_err else RuntimeError("DashScope: no models available")

    def chat_result(
        self,
        messages: List[Dict[str, str]],
        *,
        model: str,
        max_completion_tokens: int,
        timeout: float,
        response_format: Optional[Dict[str, str]] = None,
    ) -> LLMChatResult:
        """
        Send one bounded chat request and return typed content plus provider metadata.

        This opt-in path is intentionally stricter than legacy chat():
        callers must provide the model, output cap, and timeout; SDK retries are
        disabled; provider fallback is not attempted.
        """
        self._validate_chat_result_args(
            messages=messages,
            model=model,
            max_completion_tokens=max_completion_tokens,
            timeout=timeout,
            response_format=response_format,
        )
        reservation, _ = self._reserve(model, messages, max_completion_tokens)
        try:
            client = self._get_client()
            response = self._chat_result_once(
                client,
                model,
                messages,
                max_completion_tokens=max_completion_tokens,
                timeout=timeout,
                response_format=response_format,
            )
        except Exception as e:
            self._finish_billing(reservation, model, messages, {}, failed=True)
            provider_label = "DashScope" if self.provider != "openai" else "OpenAI"
            raise RuntimeError(f"{provider_label} bounded chat failed") from e

        try:
            content = self._extract_result_content(response)
            usage = self._extract_result_usage(response)
        except RuntimeError:
            raise
        provider_model = self._get_response_value(response, "model")
        if not isinstance(provider_model, str) or not provider_model.strip():
            provider_model = None
        self._finish_billing(reservation, model, messages, usage)
        record_token_usage(
            operation="llm.chat_result",
            provider=self.provider,
            requested_model=model,
            provider_model=provider_model,
            prompt_tokens=usage["prompt_tokens"],
            completion_tokens=usage["completion_tokens"],
            total_tokens=usage["total_tokens"],
            metadata={"charged_credits": True if reservation else 0},
        )
        return LLMChatResult(
            content=content,
            requested_model=model,
            provider_model=provider_model,
            prompt_tokens=usage["prompt_tokens"],
            completion_tokens=usage["completion_tokens"],
            total_tokens=usage["total_tokens"],
        )

    def _chat_result_once(
        self,
        client,
        model: str,
        messages: List[Dict[str, str]],
        *,
        max_completion_tokens: int,
        timeout: float,
        response_format: Optional[Dict[str, str]],
        enable_thinking: Optional[bool] = None,
    ):
        kwargs: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_completion_tokens": max_completion_tokens,
        }
        if response_format is not None:
            kwargs["response_format"] = response_format
        if self.provider != "openai":
            thinking = enable_thinking if enable_thinking is not None else False
            kwargs["extra_body"] = {"enable_thinking": thinking}
        request_client = client.with_options(timeout=timeout, max_retries=0)
        return request_client.chat.completions.create(**kwargs)

    @staticmethod
    def _estimated_prompt_tokens(messages: List[Dict[str, str]]) -> int:
        return max(1, math.ceil(sum(len(str(message.get("content") or "")) for message in messages) / 4))

    def _reserve(self, model: str, messages: List[Dict[str, str]], completion_tokens: int, *, provider: Optional[str] = None) -> tuple[dict[str, Any] | None, str | None]:
        context = current_compute_billing()
        reserve = context.get("reserve") if context else None
        if context is None or context.get("mode") != "platform_credits" or reserve is None:
            return None, None
        key = f"llm:{uuid.uuid4()}"
        result = reserve(provider or self.provider, model, self._estimated_prompt_tokens(messages), completion_tokens, key, key)
        return result, key

    def _finish_billing(self, reservation: dict[str, Any] | None, model: str, messages: List[Dict[str, str]], usage: Dict[str, Optional[int]], *, failed: bool = False, provider: Optional[str] = None) -> None:
        if reservation is None:
            return
        context = current_compute_billing() or {}
        if failed:
            release = context.get("release")
            if release: release(reservation["reservation_id"])
            return
        settle = context.get("settle")
        if settle:
            settle(reservation["reservation_id"], provider or self.provider, model, usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0)

    def _chat_once(
        self,
        client,
        model: str,
        messages: List[Dict[str, str]],
        response_format: Optional[Dict[str, str]],
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
        enable_thinking: Optional[bool] = None,
        provider: Optional[str] = None,
    ) -> str:
        effective_provider = provider or self.provider
        kwargs: Dict[str, Any] = {
            "model": model,
            "messages": messages,
        }
        if response_format:
            kwargs["response_format"] = response_format
        if effective_provider == "dashscope":
            thinking = enable_thinking if enable_thinking is not None else False
            kwargs["extra_body"] = {"enable_thinking": thinking}

        request_client = client
        if timeout is not None or max_retries is not None:
            options: Dict[str, Any] = {}
            if timeout is not None:
                options["timeout"] = timeout
            if max_retries is not None:
                options["max_retries"] = max_retries
            request_client = client.with_options(**options)

        reservation, _ = self._reserve(model, messages, 1024, provider=effective_provider)
        try:
            response = request_client.chat.completions.create(**kwargs)
            usage = self._extract_result_usage(response)
            self._finish_billing(reservation, model, messages, usage, provider=effective_provider)
            self._record_usage(
                response,
                model,
                metadata={"charged_credits": True if reservation else 0},
                provider=effective_provider,
            )
            return response.choices[0].message.content
        except Exception as e:
            self._finish_billing(reservation, model, messages, {}, failed=True, provider=effective_provider)
            provider_label = {"dashscope": "DashScope", "openai": "OpenAI", "minimax": "MiniMax"}.get(
                effective_provider, effective_provider
            )
            status = getattr(e, "status_code", None)
            code = self._provider_error_code(e)
            normalized_code = code.lower()
            error_text = str(e).lower()

            if effective_provider == "dashscope":
                if normalized_code == "arrearage" or "arrearage" in error_text:
                    raise RuntimeError(
                        "DashScope 账户欠费或计费异常 (Arrearage)："
                        "请联系平台管理员检查 DashScope 账户余额及结算状态。"
                    ) from None
                if (
                    status in (401, 403)
                    or normalized_code in {"invalidapikey", "accessdenied"}
                    or (status == 400 and "access denied" in error_text)
                ):
                    detail = f"{status}, {code}" if status is not None and code else (
                        str(status) if status is not None else (code or "unknown")
                    )
                    raise RuntimeError(
                        f"DashScope Access denied ({detail})：请检查当前 API Key、服务地域及所选模型的调用权限。"
                    ) from None

            if effective_provider == "minimax" and (
                status in (401, 403)
                or normalized_code in {"invalidapikey", "invalid_api_key", "unauthorized", "accessdenied", "1004", "2049"}
            ):
                detail = f"{status}, {code}" if status is not None and code else (
                    str(status) if status is not None else (code or "unknown")
                )
                raise RuntimeError(
                    f"MiniMax Access denied ({detail})：请检查当前 MiniMax API Key 及所选模型的调用权限。"
                ) from e

            raise RuntimeError(f"{provider_label} API error: {e}") from e

    @staticmethod
    def _provider_error_code(exc: Exception) -> str:
        """Extract a bounded provider error code without exposing credentials."""
        body = getattr(exc, "body", None)
        code = ""
        if isinstance(body, dict):
            error = body.get("error")
            target = error if isinstance(error, dict) else body
            code = str(target.get("code") or target.get("type") or "")
        if not code:
            code = str(getattr(exc, "code", "") or "")
        code = code.strip()
        return code if re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", code) else ""

    def _record_usage(self, response, requested_model: str, metadata: dict[str, Any] | None = None, *, provider: Optional[str] = None) -> None:
        usage = self._extract_result_usage(response)
        record_token_usage(
            operation="llm.chat",
            provider=provider or self.provider,
            requested_model=requested_model,
            provider_model=self._get_response_value(response, "model"),
            prompt_tokens=usage["prompt_tokens"],
            completion_tokens=usage["completion_tokens"],
            total_tokens=usage["total_tokens"],
            metadata=metadata or {},
        )

    def _validate_chat_result_args(
        self,
        *,
        messages: List[Dict[str, str]],
        model: str,
        max_completion_tokens: int,
        timeout: float,
        response_format: Optional[Dict[str, str]],
    ) -> None:
        if not isinstance(messages, list) or not messages:
            raise ValueError("messages must be a non-empty list")
        allowed_roles = {"system", "user", "assistant"}
        for message in messages:
            if not isinstance(message, dict):
                raise ValueError("messages must contain role/content records")
            if set(message.keys()) != {"role", "content"}:
                raise ValueError("messages must contain only role and content")
            role = message["role"]
            content = message["content"]
            if role not in allowed_roles:
                raise ValueError("message role is not supported")
            if not isinstance(content, str):
                raise ValueError("message content must be a string")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("model must be a non-empty string")
        if not isinstance(max_completion_tokens, int) or isinstance(max_completion_tokens, bool) or max_completion_tokens <= 0:
            raise ValueError("max_completion_tokens must be a positive integer")
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be a positive finite number")
        if response_format is None:
            return
        if not isinstance(response_format, dict):
            raise ValueError("response_format must be a mapping")
        if set(response_format.keys()) != {"type"} or response_format["type"] not in {"json_object", "text"}:
            raise ValueError("response_format must be {'type': 'json_object'} or {'type': 'text'}")

    def _extract_result_content(self, response) -> str:
        try:
            choices = self._get_response_value(response, "choices")
            first = choices[0]
            message = self._get_response_value(first, "message")
            content = self._get_response_value(message, "content")
        except Exception as e:
            raise RuntimeError("LLM bounded chat returned malformed response") from e
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("LLM bounded chat returned malformed response")
        return content

    def _extract_result_usage(self, response) -> Dict[str, Optional[int]]:
        usage = self._get_response_value(response, "usage")
        result: Dict[str, Optional[int]] = {}
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            value = self._get_response_value(usage, key) if usage is not None else None
            if value is None:
                result[key] = None
                continue
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise RuntimeError("LLM bounded chat returned malformed usage")
            result[key] = value
        return result

    def _get_response_value(self, item, key: str):
        if isinstance(item, dict):
            return item.get(key)
        return getattr(item, key, None)
