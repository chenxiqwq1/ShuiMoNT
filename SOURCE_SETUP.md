# Source setup

This is a clean source snapshot. Build output, virtualenv, logs, local models,
and third-party binaries are intentionally excluded.

## Requirements

- Windows 10/11 64-bit
- Python 3.11 or 3.12
- Ollama (optional, for local models)

## Run from source

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

## Third-party binaries

`tools\scrcpy\` is not included. Put scrcpy 3.3.3 and Android platform-tools
(`adb.exe`) there before building, or adjust `violet/backend.py`.

The source expects the same layout used by the release build:

```text
tools\scrcpy\scrcpy.exe
tools\scrcpy\adb.exe
```

## Build

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

## Local models

Use the in-app **本地模型管理 → 一键下载并配置**, or install manually:

```text
ollama pull qwen2.5vl:7b
ollama pull deepseek-r1:7b
```

Local model accuracy is roughly 60%–90%; see the disclaimer.

## Secrets

No API keys are stored in this repository. API keys are entered locally and
kept in QSettings on the user's machine.
