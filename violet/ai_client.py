"""Small OpenAI-compatible chat client used by the AI screen reader."""

from __future__ import annotations

import base64
import json
import socket
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass


class AIError(RuntimeError):
    pass


@dataclass
class AIConfig:
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    timeout: int = 90

    @property
    def endpoint(self) -> str:
        base = self.base_url.strip().rstrip("/")
        if not base:
            raise AIError("API 地址为空，请先在「API 设置」里填写。")
        if base.endswith("/chat/completions"):
            return base
        return base + "/chat/completions"

    @property
    def ready(self) -> bool:
        return bool(self.base_url.strip() and self.model.strip())


def _friendly_http_error(code: int, body: str) -> str:
    detail = ""
    try:
        parsed = json.loads(body)
        error = parsed.get("error")
        if isinstance(error, dict):
            detail = str(error.get("message") or error.get("code") or "")
        elif error:
            detail = str(error)
        if not detail:
            detail = str(parsed.get("message") or "")[:300]
    except Exception:
        detail = body.strip()[:300]
    lowered_detail = detail.lower()
    if "image input is not supported" in lowered_detail or "mmproj" in lowered_detail:
        return (
            "当前模型不支持图片输入。请改用视觉模型，例如 qwen2.5vl:7b 或"
            "豆包视觉模型；deepseek-r1 等纯文本模型不能识屏。"
        )
    if code == 401:
        return "API Key 无效或未授权（401）。" + (f" {detail}" if detail else "")
    if code == 403:
        return "API 拒绝访问（403），请检查 Key 权限或模型权限。" + (f" {detail}" if detail else "")
    if code == 404:
        return "接口或模型不存在（404），请检查 Base URL 与模型名。" + (f" {detail}" if detail else "")
    if code == 429:
        return "请求过于频繁或额度不足（429）。" + (f" {detail}" if detail else "")
    if 500 <= code < 600:
        return f"AI 服务暂时不可用（{code}）。" + (f" {detail}" if detail else "")
    return f"AI 接口返回 HTTP {code}。" + (f" {detail}" if detail else "")


def _extract_content(payload: dict) -> str:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise AIError("AI 返回中没有 choices。")
    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, str):
        text = content.strip()
    elif isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                if item.get("type") == "text" and item.get("text"):
                    parts.append(str(item["text"]))
                elif item.get("text"):
                    parts.append(str(item["text"]))
        text = "\n".join(parts).strip()
    else:
        text = ""
    if not text:
        text = str(message.get("reasoning_content") or "").strip()
    if not text:
        # Ollama's DeepSeek-R1 endpoint uses `reasoning` instead of the
        # OpenAI-compatible `reasoning_content`.
        text = str(message.get("reasoning") or "").strip()
    if not text:
        raise AIError("AI 返回了空内容。")
    return text


def _post(payload: dict, config: AIConfig) -> str:
    if not config.ready:
        raise AIError("还没有配置 AI 接口，请先在「API 设置」中填写地址和模型。")
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "InkToolbox/2.0",
    }
    if config.api_key.strip():
        headers["Authorization"] = f"Bearer {config.api_key.strip()}"

    request = urllib.request.Request(config.endpoint, data=body, headers=headers, method="POST")
    try:
        context = ssl.create_default_context()
        with urllib.request.urlopen(
            request, timeout=max(10, int(config.timeout)), context=context
        ) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise AIError(_friendly_http_error(exc.code, detail)) from exc
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, socket.timeout):
            raise AIError("连接 AI 接口超时。") from exc
        raise AIError(f"无法连接 AI 接口：{reason}") from exc
    except TimeoutError as exc:
        raise AIError("AI 请求超时，请检查网络或调大超时。") from exc
    except Exception as exc:  # noqa: BLE001
        raise AIError(f"AI 请求失败：{exc}") from exc

    try:
        parsed = json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError as exc:
        raise AIError("AI 返回的不是 JSON，可能是接口地址不对。") from exc
    return _extract_content(parsed)


def analyze_image(
    image_bytes: bytes,
    prompt: str,
    config: AIConfig,
    mime: str = "image/png",
    max_tokens: int = 1600,
) -> str:
    """Send a screenshot + prompt to an OpenAI-compatible vision endpoint."""
    if not image_bytes:
        raise AIError("没有可发送的截图。")
    encoded = base64.b64encode(image_bytes).decode("ascii")
    payload = {
        "model": config.model.strip(),
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt.strip()},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{encoded}"},
                    },
                ],
            }
        ],
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "stream": False,
    }
    return _post(payload, config)


def complete_text(prompt: str, config: AIConfig, max_tokens: int = 1200) -> str:
    """Text-only completion, used for DeepSeek analysis after Doubao OCR."""
    payload = {
        "model": config.model.strip(),
        "messages": [{"role": "user", "content": prompt.strip()}],
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "stream": False,
    }
    return _post(payload, config)


def list_models(config: AIConfig, timeout: int = 8) -> list[str]:
    """Best-effort GET /models for model auto-selection."""
    base = config.base_url.strip().rstrip("/")
    if not base:
        raise AIError("API 地址为空。")
    if base.endswith("/chat/completions"):
        base = base[: -len("/chat/completions")]
    url = base + "/models"
    headers = {"Accept": "application/json", "User-Agent": "InkToolbox/2.0"}
    if config.api_key.strip():
        headers["Authorization"] = f"Bearer {config.api_key.strip()}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(
            request,
            timeout=max(3, int(timeout)),
            context=ssl.create_default_context(),
        ) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise AIError(_friendly_http_error(exc.code, detail)) from exc
    except Exception as exc:  # noqa: BLE001
        raise AIError(f"无法获取模型列表：{exc}") from exc
    try:
        payload = json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError as exc:
        raise AIError("模型列表不是 JSON。") from exc
    items = payload.get("data") or payload.get("models") or []
    models: list[str] = []
    for item in items:
        if isinstance(item, str):
            models.append(item)
        elif isinstance(item, dict):
            name = item.get("id") or item.get("name") or item.get("model")
            if name:
                models.append(str(name))
    return sorted(set(models))
