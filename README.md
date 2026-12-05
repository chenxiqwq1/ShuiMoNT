# ShuiMoNT（水墨NT）

一个面向 Windows 10/11 的 **USB 投屏 + 本地 AI 识屏 + 手机答题辅助** 工具。

界面使用渐变蓝、液态玻璃与 12 栏栅格；底层基于 **scrcpy 3.3.3 + ADB 36**，模型走本机 Ollama 或兼容 OpenAI 接口的服务。

![主界面](docs/ink-ui.png)

## 功能

- **USB 投屏**：scrcpy 独立窗口，鼠标点击、键盘输入直接控制手机。
- **实时识屏**：屏幕变化检测，只保留当前题目截图；裁掉计时器区域，避免成绩页误触。
- **本地模型**：Qwen2.5-VL 识屏 + DeepSeek-R1 文本判断，不消耗云端额度。
- **三套题型策略**：单选、多选、判断各自独立；单选角色词/日期题提示，多选范围复核，判断三次裁决。
- **模拟真人**：思考停顿、选项间隔、翻页停顿、无规律疲劳、选项内随机点击。
- **一键下载并配置**：选部署磁盘，自动拉取 `qwen2.5vl:7b` + `deepseek-r1:7b`，并写回本机接口。
- **当前界面解析**：同步实时识题的题干/选项/答案；也可以手动读取 UI XML。
- **本地优先**：截图、OCR、识别历史默认只留在本机；API Key 不写日志。

![手机答题](docs/quiz.png)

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

## 项目结构

```text
app.py                    入口
violet/
  main_window.py          主窗口/侧栏
  ai_page.py              AI 识别与模型配置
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

## 准确率与边界

- 本地 7B 模型受硬件和知识面限制，正确率大约 **60%–90%**；
- 识别、OCR、题型判断和答案都可能出错；
- 自动点击只按识别结果执行，不保证答案正确；
- 正式考试请遵守学校/平台规则，本项目仅供学习、自测和辅助核对。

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
