"""Best-effort discovery of local DeepSeek / Doubao API credentials.

Only reads well-known local locations. Nothing is uploaded; the AI page shows
the source and the user can still override everything in API settings.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path


@dataclass
class FoundConfig:
    provider: str
    api_key: str = ""
    base_url: str = ""
    model: str = ""
    source: str = ""


_KEY_NAMES = {
    "deepseek": [
        "DEEPSEEK_API_KEY",
        "DEEPSEEK_KEY",
        "DEEPSEEK_APIKEY",
        "DEEPSEEK_TOKEN",
    ],
    "doubao": [
        "ARK_API_KEY",
        "DOUBAO_API_KEY",
        "DOUBAO_ARK_API_KEY",
        "VOLC_ARK_API_KEY",
        "VOLCENGINE_API_KEY",
        "ARK_TOKEN",
    ],
}
_BASE_NAMES = {
    "deepseek": ["DEEPSEEK_BASE_URL", "DEEPSEEK_API_BASE"],
    "doubao": ["ARK_BASE_URL", "DOUBAO_BASE_URL", "ARK_API_BASE"],
}
_MODEL_NAMES = {
    "deepseek": ["DEEPSEEK_MODEL"],
    "doubao": ["ARK_MODEL", "DOUBAO_MODEL"],
}


def _looks_like_key(value: str) -> bool:
    value = value.strip()
    if len(value) < 8 or any(token in value.lower() for token in ("your", "xxx", "placeholder", "****")):
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9._\-]+", value))


def _looks_like_url(value: str) -> bool:
    return value.strip().startswith(("http://", "https://"))


def _user_environment() -> dict[str, str]:
    values = dict(os.environ)
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                index = 0
                while True:
                    try:
                        name, value, _kind = winreg.EnumValue(key, index)
                    except OSError:
                        break
                    values.setdefault(name, str(value))
                    index += 1
        except Exception:
            pass
    return values


def _env_file(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return result
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if name.strip():
            result[name.strip()] = value
    return result


def _harvest_sources() -> list[tuple[str, dict[str, str]]]:
    sources: list[tuple[str, dict[str, str]]] = [("环境变量", _user_environment())]
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA", "")) if os.environ.get("APPDATA") else None
    candidates: list[Path] = [
        home / ".deepseek" / "config.json",
        home / ".config" / "deepseek" / "config.json",
        home / ".ark" / "config.json",
        home / ".doubao" / "config.json",
        Path.cwd() / ".env",
        Path.cwd() / "config.json",
        Path.cwd() / ".inktoolbox.env",
    ]
    if appdata:
        candidates += [
            appdata / "DeepSeek" / "config.json",
            appdata / "deepseek" / "config.json",
            appdata / "Doubao" / "config.json",
            appdata / "Volcengine" / "config.json",
        ]
    for path in candidates:
        if not path.exists() or not path.is_file():
            continue
        if path.suffix.lower() == ".json":
            try:
                parsed = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
                flat: dict[str, str] = {}
                _flatten_json(parsed, "", flat)
                sources.append((str(path), flat))
            except Exception:
                continue
        else:
            sources.append((str(path), _env_file(path)))
    return sources


def _flatten_json(value, prefix: str, out: dict[str, str]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            name = f"{prefix}.{key}" if prefix else str(key)
            _flatten_json(item, name, out)
    elif isinstance(value, (str, int, float)):
        out[prefix] = str(value)


def _provider_for_name(path: str) -> str:
    lowered = path.lower()
    if "deepseek" in lowered:
        return "deepseek"
    if any(token in lowered for token in ("doubao", "ark", "volc")):
        return "doubao"
    return ""


def is_local_url(url: str) -> bool:
    lowered = (url or "").strip().lower()
    return lowered.startswith(("http://127.0.0.1", "http://localhost", "http://[::1]"))


def _vision_model(model: str) -> bool:
    lowered = model.lower()
    # Ollama calls the Qwen vision models "qwen2.5vl" / "qwen3vl" (no hyphen),
    # while HuggingFace-style names use "qwen2.5-vl". Cover both spellings.
    if "qwen" in lowered and "vl" in lowered:
        return True
    return any(
        token in lowered
        for token in (
            "vision",
            "-vl",
            "vl-",
            "llava",
            "pixtral",
            "minicpm-v",
            "internvl",
            "gemma3",
            "doubao",
            "glm-4v",
            "deepseek-vl",
            "moondream",
        )
    )


@dataclass
class LocalService:
    label: str
    base_url: str
    models: list[str]
    port: int


_LOCAL_CANDIDATES = [
    (11434, "Ollama"),
    (1234, "LM Studio"),
    (8000, "vLLM"),
    (3000, "One API"),
    (8080, "Local API"),
    (5000, "Local API"),
]


def is_vision_model(model: str) -> bool:
    return _vision_model(model)


def find_local_vision_model() -> tuple[str, str] | None:
    """Return (base_url, model) for the first local vision model found."""
    for service in scan_local_services():
        for model in service.models:
            if is_vision_model(model):
                return service.base_url, model
    return None


def _models_from_payload(payload: dict) -> list[str]:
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


def _service_one(port: int, label: str) -> LocalService | None:
    base = f"http://127.0.0.1:{port}/v1"
    try:
        request = urllib.request.Request(
            base + "/models",
            headers={"Accept": "application/json", "User-Agent": "InkToolbox/2.0"},
        )
        with urllib.request.urlopen(request, timeout=0.45) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
    except Exception:
        return None
    models = _models_from_payload(payload)
    if not models:
        return None
    return LocalService(label=label, base_url=base, models=models, port=port)


def scan_local_services() -> list[LocalService]:
    """Probe all common local OpenAI-compatible servers and return their models."""
    services: list[LocalService] = []
    with ThreadPoolExecutor(max_workers=len(_LOCAL_CANDIDATES)) as pool:
        futures = {
            pool.submit(_service_one, port, label): (port, label)
            for port, label in _LOCAL_CANDIDATES
        }
        for future in as_completed(futures):
            try:
                service = future.result()
            except Exception:
                service = None
            if service is not None:
                services.append(service)
    return sorted(services, key=lambda item: item.port)


def _probe_local_endpoints() -> dict[str, FoundConfig]:
    """Find a local server that has a vision or DeepSeek model for auto-config."""
    for service in scan_local_services():
        vision_models = [model for model in service.models if _vision_model(model)]
        deepseek_models = [model for model in service.models if "deepseek" in model.lower()]
        result: dict[str, FoundConfig] = {}
        source = f"本地服务 {service.label} ({service.port})"
        if vision_models:
            result["doubao"] = FoundConfig(
                provider="doubao",
                base_url=service.base_url,
                model=vision_models[0],
                source=source,
            )
        if deepseek_models:
            result["deepseek"] = FoundConfig(
                provider="deepseek",
                base_url=service.base_url,
                model=deepseek_models[0],
                source=source,
            )
        if result:
            return result
    return {}


def discover() -> dict[str, FoundConfig]:
    found: dict[str, FoundConfig] = {}

    for source, values in _harvest_sources():
        lower_values = {str(k).lower(): (str(k), str(v)) for k, v in values.items()}
        for provider in ("deepseek", "doubao"):
            entry = found.setdefault(provider, FoundConfig(provider=provider))

            if not entry.api_key:
                for name in _KEY_NAMES[provider]:
                    item = lower_values.get(name.lower())
                    if item and _looks_like_key(item[1]):
                        entry.api_key = item[1].strip()
                        entry.source = f"{source} · {item[0]}"
                        break

            if not entry.base_url:
                for name in _BASE_NAMES[provider]:
                    item = lower_values.get(name.lower())
                    if item and _looks_like_url(item[1]):
                        entry.base_url = item[1].strip().rstrip("/")
                        entry.source = entry.source or f"{source} · {item[0]}"
                        break

            if not entry.model:
                for name in _MODEL_NAMES[provider]:
                    item = lower_values.get(name.lower())
                    if item and item[1].strip():
                        entry.model = item[1].strip()
                        break

        # JSON files often nest keys under provider-specific sections.
        for provider in ("deepseek", "doubao"):
            entry = found[provider]
            for raw_name, value in values.items():
                name = str(raw_name).lower()
                owner = _provider_for_name(name + " " + source)
                if owner != provider:
                    continue
                if not entry.api_key and ("api_key" in name or "apikey" in name or name.endswith(".key") or name.endswith("_key")):
                    if _looks_like_key(str(value)):
                        entry.api_key = str(value).strip()
                        entry.source = f"{source} · {raw_name}"
                if not entry.base_url and ("base_url" in name or "baseurl" in name):
                    if _looks_like_url(str(value)):
                        entry.base_url = str(value).strip().rstrip("/")
                if not entry.model and name.endswith("model"):
                    if str(value).strip():
                        entry.model = str(value).strip()

    for key, local in _probe_local_endpoints().items():
        entry = found.get(key)
        if entry is None or not entry.api_key:
            if entry is None or not entry.base_url:
                found[key] = local

    return {key: value for key, value in found.items() if value.api_key or value.base_url or value.model}
