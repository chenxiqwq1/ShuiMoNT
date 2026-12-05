# 第三方二进制

这个目录默认不提交可执行文件，避免把第三方二进制塞进 Git 历史。

运行/打包前放入：

```text
tools\scrcpy\scrcpy.exe
tools\scrcpy\adb.exe
tools\scrcpy\*.dll
```

推荐版本：

- scrcpy 3.3.3：<https://github.com/Genymobile/scrcpy/releases>
- Android platform-tools（adb）：<https://developer.android.com/tools/releases/platform-tools>

也可以只放 `adb.exe` 和它的依赖，然后修改 `violet/backend.py` 里的路径。

这些文件遵循各自的许可证，详见根目录 `THIRD_PARTY_NOTICES.md`。
