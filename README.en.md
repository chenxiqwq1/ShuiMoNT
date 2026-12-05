# ShuiMoNT (水墨NT)

[中文](README.md) · **English**

> ⚠️ **Intended use**: this project is for **learning, self-testing and cross-checking study material only**. Do not use it in formal exams, proctored sessions, or any scenario where automation is explicitly forbidden. Read the [Disclaimer](#disclaimer) at the bottom before you use it. Recognition and auto-clicking can both be wrong — judge the answers yourself.

**ShuiMoNT (水墨NT)** is a **USB screen mirroring + AI screen-reading** tool for Windows: it mirrors an Android phone's screen onto your PC, reads the question with a local model or a cloud LLM API, parses the options, and can click on your behalf when you ask it to.

The UI is gradient-blue liquid glass on a 12-column grid; under the hood it is built on **scrcpy 3.3.3 + ADB 36**, and models come either from local Ollama or from any OpenAI-compatible endpoint.

![Main window](docs/ink-ui.png)

## Features

Mirroring runs over USB through **scrcpy 3.3.3 + ADB 36**, and both mouse and keyboard drive the phone directly. Screen reading supports two paths: local **Ollama** running `qwen2.5vl:7b` for recognition plus `deepseek-r1:7b` for reasoning, or a cloud API that speaks the OpenAI protocol — DeepSeek, Doubao / Volcengine Ark, Qwen, and so on. **Local mode** spends no cloud quota and keeps screenshots and text on your machine; **API mode** is for stronger vision/text capability, or when local VRAM is not enough. Both modes share the same question-recognition and answering pipeline; switch between them in **API Settings**.

Live reading keeps only the current question's screenshot and crops the timer area so result pages are not misread. Single-choice, multiple-choice and true/false each have their own strategy: single-choice gets role-word / date hints, multiple-choice gets a range re-check of the stem, true/false gets a three-pass ruling. Thinking pauses, option intervals and page-turn delays are adjustable, fatigue fires at random probability, and clicks land at random positions **inside the correct option only** — the chosen answer never changes. Model management downloads and configures local models in one click, and also supports cloud Base URL, model name, API key and a connectivity check.

**At a glance:**

- **USB mirroring** — scrcpy window; mouse clicks and keyboard input control the phone.
- **Live screen reading** — change detection keeps only the current question; the timer area is cropped.
- **Dual-mode models** — local Qwen2.5-VL + DeepSeek-R1, or any OpenAI-compatible cloud API.
- **Three question strategies** — single / multiple / true-false, each independent.
- **Human-like behaviour** — thinking pauses, option gaps, page-turn gaps, random fatigue, clicks randomised inside the chosen option.
- **One-click model setup** — pick a disk, pull `qwen2.5vl:7b` + `deepseek-r1:7b`, wire the local endpoint back in.
- **Current-screen parsing** — syncs the live question, options and answer; the UI XML can also be read manually.
- **Local first** — screenshots, OCR text and history stay on the machine by default; API keys are never written to logs.

![Quiz mode](docs/quiz.png)

## Where it fits

It is useful for **presenting, screen recording and remote assistance** from a PC, and for **class practice, self-testing and reviewing wrong answers**. Use a small local model when VRAM is tight; switch to a cloud API when you want higher accuracy.

It is a "**look yourself, decide yourself**" assistant — not a replacement for human answering in a formal exam.

## Quick start (from source)

Requirements: Windows 10/11 64-bit, Python 3.11/3.12.

```powershell
git clone https://github.com/chenxiqwq1/ShuiMoNT.git ShuiMoNT
cd ShuiMoNT
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Third-party binaries are not committed to the repo. Before running or building, put **scrcpy 3.3.3** and **Android platform-tools** here:

```text
tools\scrcpy\scrcpy.exe
tools\scrcpy\adb.exe
```

See [tools/README.md](tools/README.md).

## Local models

Open **Local model management → Download and configure**, pick a disk, and the app will:

```text
download qwen2.5vl:7b  (screen reading)
download deepseek-r1:7b (reasoning)
write OLLAMA_MODELS
restart Ollama
point the local endpoint at http://127.0.0.1:11434/v1
```

Or do it by hand:

```powershell
ollama pull qwen2.5vl:7b
ollama pull deepseek-r1:7b
```

## Build

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

The output lands in `dist\ShuiMoNT.exe`, with `SHA256SUMS.txt` written next to it.

## Usage

1. On the phone, enable Developer options → USB debugging;
2. Connect to the PC and allow debugging;
3. Pick the device → start mirroring;
4. Open **Quiz**; leave the question type on **Auto detect** for the first run;
5. Turn **Auto click** off and use **Parse only** to compare results first;
6. Then enable auto click and human-like behaviour.

> Full documentation: [docs/README.full.md](docs/README.full.md) (Chinese).

## How it works / prerequisites

- The program never modifies the phone: no root, no Xposed, no hooking of any app. Everything happens on the PC over ADB and scrcpy.
- The phone only needs **USB debugging** turned on, and it can be turned off afterwards.
- Whether the phone side can notice anything depends on the OS version, the vendor ROM and how the target app is implemented — **no guarantee is made**.
- Huawei devices use a different ADB implementation and may fail to connect (not tested on real hardware).

## Project layout

```text
app.py                    entry point
violet/
  main_window.py          main window / sidebar
  ai_page.py              AI recognition and model config (incl. cloud API settings)
  local_models_page.py    local model management
  quiz_page.py            quiz page and scheduling
  quiz/                   independent single / multiple / true-false strategies
  sim_human.py            human-like behaviour panel (liquid glass)
  quiz_watch.py           live screenshots and change detection
  ui_automation.py        UIAutomator XML parsing
assets/                   icons and UI artwork
docs/                     screenshots and full documentation
tools/                    third-party binaries (not committed)
```

## Disclaimer

> **This code is for technical exchange and study only. Do not use it for anything illegal or against the rules.**

- **Accuracy is not guaranteed**: local 7B models are roughly **60%–90%** accurate; cloud models are usually stronger but still not always right. Recognition, OCR, question-type detection and answer parsing can all fail.
- **Auto-clicking carries risk**: it only executes what recognition produced. It does not guarantee the answer is correct, and it does not guarantee freedom from mis-clicks or missed clicks.
- **Cloud APIs send data out**: with a cloud API, the stem, the options and the screenshots are sent to that provider, may cost money, and are covered by its privacy policy. API keys are stored locally only, but you are responsible for trusting the provider.
- **Learning and self-testing only**: in formal exams, proctored sessions or anywhere automation is explicitly forbidden, follow your school, platform and local regulations and do not use this.
- **Unsigned binary**: the build is not code-signed, so Windows may warn about an unknown publisher. Get it from a trusted source and verify the hash.
- **At your own risk**: any grades, accounts, devices, costs or data affected by using this program are your own responsibility.

## Privacy

- Screenshots, OCR text and recognition history are stored locally by default;
- Local models run in your own Ollama;
- If you configure a cloud API, the related content is sent to that provider;
- The repository contains no API keys.

## License

[MIT](LICENSE)

## Acknowledgements

- [scrcpy](https://github.com/Genymobile/scrcpy)
- [Android platform-tools](https://developer.android.com/tools/releases/platform-tools)
- [Ollama](https://ollama.com/)
- PySide6 / Qt
- DeepSeek, Qwen
