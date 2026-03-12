import json
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any

from anthropic import Anthropic
from openai import OpenAI


@dataclass
class LLMConfig:
    provider: str
    model: str
    api_key: str | None
    base_url: str | None
    temperature: float
    max_tokens: int


class BlockText:
    def __init__(self, text: str):
        self.type = "text"
        self.text = text


class BlockToolUse:
    def __init__(self, block_id: str, name: str, input_data: dict[str, Any]):
        self.type = "tool_use"
        self.id = block_id
        self.name = name
        self.input = input_data


class UnifiedResponse:
    def __init__(self, content: list[Any], stop_reason: str):
        self.content = content
        self.stop_reason = stop_reason


class _LangfuseObserver:
    def __init__(self):
        self._enabled = False
        self._client = None
        public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
        secret_key = os.getenv("LANGFUSE_SECRET_KEY")
        if not public_key or not secret_key:
            return
        try:
            from langfuse import Langfuse
            host = os.getenv("LANGFUSE_HOST")
            kwargs: dict[str, Any] = {
                "public_key": public_key,
                "secret_key": secret_key,
            }
            if host:
                kwargs["host"] = host
            self._client = Langfuse(**kwargs)
            base_url = os.getenv("LANGFUSE_BASE_URL")
            if base_url:
                self._client.set_base_url(base_url)
            self._enabled = True
        except Exception:
            self._enabled = False
            self._client = None

    def capture(
        self,
        provider: str,
        model: str,
        request_payload: dict[str, Any],
        response_payload: dict[str, Any] | None,
        error: Exception | None,
        duration_ms: int,
    ):
        if not self._enabled or self._client is None:
            return
        try:
            trace = self._client.trace(
                name="agent-llm-call",
                metadata={
                    "provider": provider,
                    "duration_ms": duration_ms,
                    "error": str(error) if error else None,
                },
            )
            trace.generation(
                name="messages.create",
                model=model,
                input=request_payload,
                output=response_payload,
                metadata={
                    "provider": provider,
                    "error": str(error) if error else None,
                },
            )
            self._client.flush()
        except Exception:
            return


class _AnthropicMessagesAPI:
    def __init__(self, client: Anthropic, cfg: LLMConfig, observer: _LangfuseObserver):
        self._client = client
        self._cfg = cfg
        self._observer = observer

    def create(
        self,
        *,
        model: str | None = None,
        system: str | None = None,
        messages: list[dict[str, Any]] | None = None,
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ):
        payload = {
            "model": model or self._cfg.model,
            "system": system,
            "messages": messages or [],
            "tools": tools or [],
            "max_tokens": max_tokens or self._cfg.max_tokens,
            "temperature": self._cfg.temperature if temperature is None else temperature,
        }
        t0 = time.time()
        error = None
        response = None
        try:
            response = self._client.messages.create(**payload)
            return response
        except Exception as e:
            error = e
            raise
        finally:
            self._observer.capture(
                provider=self._cfg.provider,
                model=payload["model"],
                request_payload=payload,
                response_payload={"stop_reason": getattr(response, "stop_reason", None)} if response else None,
                error=error,
                duration_ms=int((time.time() - t0) * 1000),
            )


class _OpenAICompatMessagesAPI:
    def __init__(self, client: OpenAI, cfg: LLMConfig, observer: _LangfuseObserver):
        self._client = client
        self._cfg = cfg
        self._observer = observer

    def create(
        self,
        *,
        model: str | None = None,
        system: str | None = None,
        messages: list[dict[str, Any]] | None = None,
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> UnifiedResponse:
        openai_messages = _to_openai_messages(system, messages or [])
        payload = {
            "model": model or self._cfg.model,
            "messages": openai_messages,
            "tools": _to_openai_tools(tools or []),
            "temperature": self._cfg.temperature if temperature is None else temperature,
            "max_tokens": max_tokens or self._cfg.max_tokens,
        }
        t0 = time.time()
        error = None
        completion = None
        try:
            completion = self._client.chat.completions.create(**payload)
            normalized = _from_openai_completion(completion)
            return normalized
        except Exception as e:
            error = e
            raise
        finally:
            self._observer.capture(
                provider=self._cfg.provider,
                model=payload["model"],
                request_payload=payload,
                response_payload={"id": getattr(completion, "id", None)} if completion else None,
                error=error,
                duration_ms=int((time.time() - t0) * 1000),
            )


class UnifiedLLMClient:
    def __init__(self, messages_api: Any):
        self.messages = messages_api


def load_llm_config() -> LLMConfig:
    provider = os.getenv("LLM_PROVIDER", "anthropic").strip().lower()
    api_key = os.getenv("LLM_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    base_url = os.getenv("LLM_BASE_URL") or os.getenv("ANTHROPIC_BASE_URL")
    model = os.getenv("LLM_MODEL") or os.getenv("MODEL_ID") or "claude-sonnet-4-6"
    temperature = _read_float("LLM_TEMPERATURE", 0.1)
    max_tokens = _read_int("LLM_MAX_TOKENS", 4096)
    if not base_url:
        base_url = _default_base_url(provider)
    return LLMConfig(
        provider=provider,
        model=model,
        api_key=api_key,
        base_url=base_url,
        temperature=temperature,
        max_tokens=max_tokens,
    )


def create_client(cfg: LLMConfig | None = None) -> UnifiedLLMClient:
    cfg = cfg or load_llm_config()
    observer = _LangfuseObserver()
    if cfg.provider == "anthropic":
        if cfg.base_url:
            os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)
        anthropic_client = Anthropic(api_key=cfg.api_key, base_url=cfg.base_url)
        return UnifiedLLMClient(_AnthropicMessagesAPI(anthropic_client, cfg, observer))
    openai_client = OpenAI(api_key=cfg.api_key, base_url=cfg.base_url)
    return UnifiedLLMClient(_OpenAICompatMessagesAPI(openai_client, cfg, observer))


def _default_base_url(provider: str) -> str | None:
    return {
        "anthropic": "https://api.anthropic.com",
        "openai": "https://api.openai.com/v1",
        "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
        "glm": "https://open.bigmodel.cn/api/paas/v4",
        "minimax": "https://api.minimax.chat/v1",
        "deepseek": "https://api.deepseek.com/v1",
    }.get(provider)


def _read_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _read_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _to_openai_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    converted = []
    for tool in tools:
        converted.append({
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "parameters": tool.get("input_schema", {"type": "object", "properties": {}}),
            },
        })
    return converted


def _to_openai_messages(system: str | None, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    converted: list[dict[str, Any]] = []
    if system:
        converted.append({"role": "system", "content": system})
    for msg in messages:
        role = msg.get("role")
        content = msg.get("content")
        if role == "assistant":
            converted.extend(_assistant_to_openai(content))
            continue
        if role == "user" and isinstance(content, list):
            tool_results = []
            for block in content:
                if _block_type(block) == "tool_result":
                    tool_results.append({
                        "role": "tool",
                        "tool_call_id": _block_field(block, "tool_use_id", ""),
                        "content": str(_block_field(block, "content", "")),
                    })
            if tool_results:
                converted.extend(tool_results)
                continue
        converted.append({"role": role, "content": _stringify_content(content)})
    return converted


def _assistant_to_openai(content: Any) -> list[dict[str, Any]]:
    if not isinstance(content, list):
        return [{"role": "assistant", "content": _stringify_content(content)}]
    text_parts = []
    tool_calls = []
    for block in content:
        t = _block_type(block)
        if t == "text":
            text_parts.append(_block_field(block, "text", ""))
            continue
        if t == "tool_use":
            tool_calls.append({
                "id": _block_field(block, "id", f"call_{uuid.uuid4().hex[:12]}"),
                "type": "function",
                "function": {
                    "name": _block_field(block, "name", ""),
                    "arguments": json.dumps(_block_field(block, "input", {}), ensure_ascii=False),
                },
            })
    if tool_calls:
        return [{
            "role": "assistant",
            "content": "\n".join([p for p in text_parts if p]).strip() or None,
            "tool_calls": tool_calls,
        }]
    return [{"role": "assistant", "content": "\n".join([p for p in text_parts if p]).strip()}]


def _from_openai_completion(completion: Any) -> UnifiedResponse:
    choice = completion.choices[0]
    msg = choice.message
    blocks: list[Any] = []
    if msg.content:
        blocks.append(BlockText(msg.content))
    for tc in msg.tool_calls or []:
        raw_args = tc.function.arguments or "{}"
        try:
            parsed = json.loads(raw_args)
        except Exception:
            parsed = {"raw": raw_args}
        blocks.append(BlockToolUse(tc.id or f"call_{uuid.uuid4().hex[:12]}", tc.function.name, parsed))
    stop_reason = "tool_use" if (msg.tool_calls and len(msg.tool_calls) > 0) else "end_turn"
    return UnifiedResponse(content=blocks, stop_reason=stop_reason)


def _block_type(block: Any) -> str:
    if isinstance(block, dict):
        return str(block.get("type", ""))
    return str(getattr(block, "type", ""))


def _block_field(block: Any, field: str, default: Any) -> Any:
    if isinstance(block, dict):
        return block.get(field, default)
    return getattr(block, field, default)


def _stringify_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if _block_type(block) == "text":
                parts.append(str(_block_field(block, "text", "")))
        return "\n".join(parts)
    return str(content)
