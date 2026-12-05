"""Small, dependency-free Ollama controller for the local-model page."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .backend import CREATE_NO_WINDOW

OLLAMA_API = "http://127.0.0.1:11434"
OLLAMA_DOWNLOAD = "https://ollama.com/download"


class LocalModelError(RuntimeError):
    pass


@dataclass
class LocalModel:
    name: str
    size: int
    modified: str = ""
    parameter_size: str = ""
    loaded: bool = False

    @property
    def size_text(self) -> str:
        return format_bytes(self.size)


def find_ollama() -> str:
    found = shutil.which("ollama")
    if found:
        return found
    candidates = [
        Path("D:/Working/Ollama/ollama.exe"),
        Path("D:/Ollama/ollama.exe"),
        Path(os.environ.get("OLLAMA_EXE", "")) if os.environ.get("OLLAMA_EXE") else Path("__missing__"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",
        Path(os.environ.get("ProgramFiles", "")) / "Ollama" / "ollama.exe",
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Ollama" / "ollama.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return ""


def _run_hidden(args: list[str], timeout: float = 10.0) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )


def get_version() -> str:
    exe = find_ollama()
    if not exe:
        return ""
    try:
        proc = _run_hidden([exe, "--version"], timeout=8)
    except Exception:
        return ""
    text = (proc.stdout or proc.stderr).decode("utf-8", "replace").strip()
    return text


def _api_get(path: str, timeout: float = 2.0) -> dict:
    request = urllib.request.Request(
        OLLAMA_API + path,
        headers={"Accept": "application/json", "User-Agent": "InkToolbox/2.0"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def _api_post(path: str, payload: dict, timeout: float = 300.0) -> dict:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        OLLAMA_API + path,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "InkToolbox/2.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def service_running() -> bool:
    try:
        _api_get("/api/tags", timeout=1.2)
        return True
    except Exception:
        return False


def _loaded_names() -> set[str]:
    try:
        payload = _api_get("/api/ps", timeout=1.5)
    except Exception:
        return set()
    names: set[str] = set()
    for item in payload.get("models", []):
        name = item.get("name") or item.get("model")
        if name:
            names.add(str(name))
    return names


def list_models() -> list[LocalModel]:
    if not service_running():
        return []
    try:
        payload = _api_get("/api/tags", timeout=4)
    except Exception as exc:
        raise LocalModelError(f"读取模型列表失败：{exc}") from exc
    loaded = _loaded_names()
    models: list[LocalModel] = []
    for item in payload.get("models", []):
        name = item.get("name") or item.get("model") or ""
        if not name:
            continue
        details = item.get("details") or {}
        models.append(
            LocalModel(
                name=name,
                size=int(item.get("size") or 0),
                modified=str(item.get("modified_at") or ""),
                parameter_size=str(details.get("parameter_size") or ""),
                loaded=name in loaded,
            )
        )
    models.sort(key=lambda item: item.name.lower())
    return models


def loaded_models() -> list[str]:
    return sorted(_loaded_names())


def start_service() -> None:
    exe = find_ollama()
    if not exe:
        raise LocalModelError("没有找到 Ollama，请先安装：https://ollama.com/download")
    if service_running():
        return
    env = os.environ.copy()
    if not env.get("OLLAMA_MODELS"):
        d_models = Path("D:/Working/Ollama/models")
        env["OLLAMA_MODELS"] = str(d_models if d_models.exists() else model_folder())
    subprocess.Popen(
        [exe, "serve"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=CREATE_NO_WINDOW,
        env=env,
    )
    deadline = time.time() + 20
    while time.time() < deadline:
        if service_running():
            return
        time.sleep(0.5)
    raise LocalModelError("Ollama 启动超时。请打开终端运行 `ollama serve` 查看报错。")


def stop_service() -> None:
    """Stop the Ollama service and unload every model."""
    try:
        _api_post("/api/generate", {"model": "", "keep_alive": 0}, timeout=1.5)
    except Exception:
        pass
    for image in ("ollama.exe", "ollama app.exe"):
        try:
            _run_hidden(["taskkill", "/F", "/IM", image], timeout=8)
        except Exception:
            pass
    deadline = time.time() + 8
    while time.time() < deadline and service_running():
        time.sleep(0.4)
    if service_running():
        raise LocalModelError("Ollama 服务仍在运行，可能由系统托盘自动重启。")


def load_model(name: str) -> None:
    if not name:
        raise LocalModelError("没有选择模型。")
    try:
        _api_post(
            "/api/generate",
            {"model": name, "prompt": "", "keep_alive": "10m", "stream": False},
            timeout=300,
        )
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise LocalModelError(f"加载失败（HTTP {exc.code}）：{detail[:300]}") from exc
    except Exception as exc:
        raise LocalModelError(f"加载失败：{exc}") from exc


def unload_model(name: str) -> None:
    if not name:
        raise LocalModelError("没有选择模型。")
    try:
        _api_post(
            "/api/generate",
            {"model": name, "prompt": "", "keep_alive": 0, "stream": False},
            timeout=15,
        )
        return
    except Exception:
        pass
    exe = find_ollama()
    if not exe:
        raise LocalModelError("没有找到 Ollama。")
    try:
        _run_hidden([exe, "stop", name], timeout=15)
    except Exception as exc:
        raise LocalModelError(f"卸载失败：{exc}") from exc


def model_folder() -> Path:
    configured = os.environ.get("OLLAMA_MODELS", "").strip()
    if configured:
        return Path(configured)
    d_path = Path("D:/Working/Ollama/models")
    if d_path.exists():
        return d_path
    return Path.home() / ".ollama" / "models"


def format_bytes(value: int) -> str:
    if value <= 0:
        return "-"
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(value)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{value} B"
