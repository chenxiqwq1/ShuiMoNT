# ShuiMoNT（水墨NT）

**中文** · [English](README.en.md)

> ⚠️ **用途提醒**：本项目仅供**学习、自测与辅助核对**。请勿用于正式考试、监考，或任何明确禁止自动化的场景；使用前请先读文末的[免责声明](#免责声明)。识别与自动点击都可能出错，答案请自己判断。

**ShuiMoNT（水墨NT）** 是一款面向 Windows 的 **USB 投屏 + AI 识屏** 工具：把安卓手机画面投到电脑，用本地模型或云端大模型 API 读题、解析选项，并在需要时辅助点击。

界面使用渐变蓝、液态玻璃与 12 栏栅格；底层基于 **scrcpy 3.3.3 + ADB 36**，模型走本机 Ollama 或兼容 OpenAI 接口的服务。

![主界面](docs/ink-ui.png)

## 功能

功能上，它基于 **scrcpy 3.3.3 + ADB 36** 做 USB 投屏，支持鼠标、键盘直接控制手机；识屏同时支持两条路：本机 **Ollama** 跑 `qwen2.5vl:7b` 识屏、`deepseek-r1:7b` 判断，也可以接入兼容 OpenAI 接口的云端 API，例如 DeepSeek、豆包/火山方舟、通义千问等。**本地模式**不消耗云端额度、截图和文字不出本机；**API 模式**适合需要更强视觉/文本能力、或本机显存不够的场景。两种模式共用同一套识题与答题流程，在「API 设置」里切换即可。

实时识题只保留当前题目截图，裁掉计时器区域，避免成绩页误触；**单选、多选、判断各有一套独立策略**，单选做角色词/日期题提示，多选做题干范围复核，判断做三次裁决；还可以调整思考停顿、选项间隔、翻页停顿，疲劳触发改成随机概率，点击位置只在正确答案选项内随机，不改变答案。模型管理支持本地一键下载配置，也支持云端 Base URL、模型名和 Key 的配置与模型检测。

**速览：**

- **USB 投屏**：scrcpy 独立窗口，鼠标点击、键盘输入直接控制手机。
- **实时识屏**：屏幕变化检测，只保留当前题目截图；裁掉计时器区域，避免成绩页误触。
- **双模式模型**：本地 Qwen2.5-VL 识屏 + DeepSeek-R1 判断；或接兼容 OpenAI 接口的云端 API。
- **三套题型策略**：单选、多选、判断各自独立；单选角色词/日期题提示，多选范围复核，判断三次裁决。
- **模拟真人**：思考停顿、选项间隔、翻页停顿、无规律疲劳、选项内随机点击。
- **一键下载并配置**：选部署磁盘，自动拉取 `qwen2.5vl:7b` + `deepseek-r1:7b`，并写回本机接口。
- **当前界面解析**：同步实时识题的题干/选项/答案；也可以手动读取 UI XML。
- **本地优先**：截图、OCR、识别历史默认只留在本机；API Key 不写日志。

![手机答题](docs/quiz.png)

## 适用场景

它适合把手机操作投到电脑做**演示、录屏、远程协助**，也适合**课堂练习、课后自测、错题核对**；本机显存有限时用本地小模型，追求更高正确率时接云端 API。

它的定位是「**自己看、自己判断**」的辅助工具，不适合替代正式考试中的人工作答。

## 快速开始（源码）

要求：Windows 10/11 64 位、Python 3.11/3.12。

```powershell
git clone https://github.com/chenxiqwq1/ShuiMoNT.git ShuiMoNT
cd ShuiMoNT
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

第三方二进制不提交到仓库。运行或打包前，把 **scrcpy 3.3.3** 与 **Android platform-tools** 放到：

```text
tools\scrcpy\scrcpy.exe
tools\scrcpy\adb.exe
```

详见 [tools/README.md](tools/README.md)。

## 本地模型

进入 **本地模型管理 → 一键下载并配置**，选择磁盘后会自动：

```text
下载 qwen2.5vl:7b（识屏）
下载 deepseek-r1:7b（判断）
写入 OLLAMA_MODELS
重启 Ollama
配置本机接口 http://127.0.0.1:11434/v1
```

也可以手动：

```powershell
ollama pull qwen2.5vl:7b
ollama pull deepseek-r1:7b
```

## 打包

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

输出在 `dist\ShuiMoNT.exe`，`SHA256SUMS.txt` 会写入同目录。

## 使用方式

1. 手机开启开发者选项 → USB 调试；
2. 连接电脑并允许调试；
3. 选择设备 → 开始投屏；
4. 进入「手机答题」，题型建议先选「自动识别」；
5. 建议先取消「自动点击」用「只解析」核对；
6. 需要自动作答时，再勾选自动点击和模拟真人。

> 详细说明见 [docs/README.full.md](docs/README.full.md)。

## 工作原理与前提

- 程序本身不改动手机：不 root、不装 Xposed、不 hook 任何 App，只在电脑端通过 ADB 与 scrcpy 操作。
- 手机端只需开启「USB 调试」，用完可以关。
- 关于能否被手机端感知：取决于系统版本、厂商 ROM 与目标 App 的实现，**本项目不做保证**。
- 华为设备的 ADB 协议与标准实现不同，可能无法连接（未做真机验证）。

## 项目结构

```text
app.py                    入口
violet/
  main_window.py          主窗口/侧栏
  ai_page.py              AI 识别与模型配置（含云端 API 设置）
  local_models_page.py    本地模型管理
  quiz_page.py            手机答题页面与调度
  quiz/                   单选/多选/判断独立策略
  sim_human.py            模拟真人液态玻璃面板
  quiz_watch.py           实时截图与变化检测
  ui_automation.py        UIAutomator XML 解析
assets/                   图标与界面素材
docs/                     截图与完整说明
tools/                    第三方二进制（不提交）
```

## 免责声明

> **本代码仅供技术交流学习，请勿用于任何违规违法行为。**

- **正确率不保证**：本地 7B 模型正确率大约 **60%–90%**，云端模型通常更强，但同样不保证全对；识别、OCR、题型判断和答案解析都可能出错。
- **自动点击有风险**：自动点击只按识别结果执行，不保证答案正确，也不保证不会误点、漏点。
- **云端 API 会外传数据**：使用云端 API 时，题干、选项和截图会发送到对应服务商，可能产生费用，并受其隐私政策约束。API Key 只保存在本机，但请自行确认服务商可信。
- **仅供学习与自测**：正式考试、监考或明确禁止自动化的场景，请遵守学校、平台和当地规定，不要使用。
- **未签名程序**：程序未做数字签名，Windows 可能提示「未知发布者」，请从可信来源获取并核对哈希。
- **风险自担**：使用本程序产生的成绩、账号、设备、费用或数据风险，由使用者自行承担。

## 隐私

- 截图、OCR 文本、识别历史默认保存在本机；
- 本地模型通过本机 Ollama 运行；
- 如果自行配置云端 API，相关内容会发送到对应服务商；
- 仓库不包含任何 API Key。

## 许可证

[MIT](LICENSE)

## 致谢

- [scrcpy](https://github.com/Genymobile/scrcpy)
- [Android platform-tools](https://developer.android.com/tools/releases/platform-tools)
- [Ollama](https://ollama.com/)
- PySide6 / Qt
- DeepSeek、Qwen
