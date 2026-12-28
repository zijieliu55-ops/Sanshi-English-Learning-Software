# 叁拾英语 2.0.0 · 源码维护说明

面向开发者与维护者。想直接学习请先读 [操作手册](docs/USER_MANUAL.md)；想了解产品为何这样设计、界面与数据如何组织，请读 [设计说明书](docs/DESIGN.md)。

## 1. 技术栈与目录

- Python 3.10+，运行时依赖仅 Flask ≥ 3.0；界面为原生 HTML / CSS / JavaScript，无 Node 构建步骤、无外部 CDN。
- SQLite 本机持久化；Flask 只监听 `127.0.0.1`。`desktop.py` 用标准库 Tk 做 Windows 控制窗并打开 Edge 应用窗口。
- `app.py`：可用浏览器访问的本地 Web 服务（`python app.py --port 8876`）。`desktop.py`：PyInstaller 桌面入口。
- `companion/`：`db.py` 数据库；`assessment.py` 诊断；`planner.py` / `study_plan.py` / `growth.py` 目标、计划、档案；`learning.py` 词汇、语法、阅读、完形、翻译、复习与计时；`speaking.py` 口语；`studio.py` / `writing_growth.py` 写作与阶段成长；`ai.py` / `ai_reviews.py` 可选 AI；`offline_rules.py` 本地规则。
- `content/`：原创课程数据。`static/`：前端与品牌图片。`assets/`：图标母版与 ICO/ICNS。`tests/`：标准库 unittest。`docs/`：文档与真实截图。
- `sanshi.spec`：windowed onefile 打包配置；`启动叁拾英语.bat`：Windows 源码启动脚本；`requirements-dev.txt`：打包与图标工具。

```powershell
cd source/2.0.0
python -m pip install -r requirements.txt
python app.py --port 8765
```

首次使用建议先设临时数据库，避免开发调试写进个人学习记录：

```powershell
$env:ENGLISH_COMPANION_DB="$env:TEMP\sanshi-dev\learning.sqlite3"
python app.py --port 8876
# 浏览器打开 http://127.0.0.1:8876
```

## 2. 数据位置与兼容标识

| 启动方式 | 学习记录默认位置 | 说明 |
| --- | --- | --- |
| Windows EXE | `%LOCALAPPDATA%\EnglishCompanion\data\learning.sqlite3` | 与用户名绑定；同机多个 EXE 副本默认共享。录音等也在此内部目录。 |
| `python app.py` / 源码桌面入口 | `source/2.0.0/data/learning.sqlite3` | 首次运行创建；**不提交、不放进发布压缩包、不复制到桌面交付源码。** |

- `EnglishCompanion` **不是显示给用户的产品名**，是 2.0.0 为保留旧学习记录继续使用的内部数据目录。`ENGLISH_COMPANION_DATA`、`ENGLISH_COMPANION_DB`、`ENGLISH_COMPANION_MATERIALS`、`ENGLISH_COMPANION_AI_BASE`、`ENGLISH_COMPANION_AI_KEY`、`ENGLISH_COMPANION_AI_MODEL` 等环境变量和桌面活动标记 UA 也是兼容接口，不要无故改名。
- 浏览器旧版本留下 `shiji-draft:*`、`shiji-active` 会话键。新版只写入 `sanshi-draft:*`、`sanshi-active`，读取时优先新键、回退旧键。保留这两个旧键字面用于本地草稿兼容，不是可见品牌。`window.Sanshi` 是新前端命名空间。
- 备份：退出应用后复制整个数据目录；恢复时退出应用后放回，不要覆盖正在写入的数据库。不同电脑之间没有自动迁移。
- 修改表结构前先备份，并用旧版本创建的数据库做迁移冒烟；不要运行清空用户数据库的“修复”。

## 3. 测试与质量检查

```powershell
python -W ignore -m unittest discover -s tests -q
node --check static/app.js
node --check static/growth.js
python -m compileall -q app.py desktop.py companion
```

- 测试用临时数据库/临时目录隔离；不要指向真实 `%LOCALAPPDATA%`。完整测试约 15 秒，不会调用外部 AI（AI 用替身响应或离线路径验证）。
- `tests/test_action_buttons.py` 检查关键按钮分发与阅读“再讲一次”严格追加、不重绘原讲解；`test_navigation_state.py` 检查切页挂起和仅完成才落账；`test_brand_refresh.py` 检查新字标、favicon/manifest、多尺寸 ICO、命名空间及旧键回退。
- 修改教学数据、判题或评分规则时，针对错题回收、计划重排、诊断未测、跨日/时区边界补回归测试；不要只更新快照哈希来让测试变绿。
- 注释清理改变了部分测试寻找的分节标记时，应修正测试定位到下一真实分段，不得恢复无意义的装饰横幅。详见 [docs/COMMENT_AUDIT.md](docs/COMMENT_AUDIT.md)。

2.0.0 本次交付运行结果与完整验证见 [releases/2.0.0/RELEASE_NOTES.md](../../releases/2.0.0/RELEASE_NOTES.md)。

## 4. 重新生成图标（可选）

```powershell
cd ..\..
python -m pip install Pillow
python scripts\generate_icons.py
```

- 脚本用 Pillow 与系统楷体 `C:\Windows\Fonts\STXINGKA.TTF` 从母版渲染，写入 `source/2.0.0/assets/sanshi*` 与 `static/favicon*`、`static/icons/*`。运行后检查 `git status`；图标本身会再进网页截图与 EXE 构建。
- `assets/sanshi-master.png`（1024）、`sanshi.webp`（512）、`sanshi.icns`（1024）、`sanshi.ico`（16/32/48/64/128/256）以及 `assets/icons/`、`static/icons/` 的多尺寸 PNG 是同一母版生成。设计含义见 [DESIGN.md](docs/DESIGN.md)。
- 没有安装 `cairosvg` 也可生成；Pillow 只用于图标与截图制作，不是运行时必需依赖。打包后的程序不调用生成脚本。

## 5. 重新构建 Windows EXE

要求：Windows 64 位、Python 3.10+、可安装 PyInstaller 与 Flask。推荐干净的构建终端，在 `source/2.0.0` 下：

```powershell
python -m pip install -r requirements-dev.txt
python -m PyInstaller --noconfirm --clean sanshi.spec
```

- 输出 `source/2.0.0/dist/叁拾英语.exe`（windowed onefile）。`datas` 仅收 `static`、`content`、`assets`；**不会打包 `data/`、测试、文档或用户教材**。`collect_submodules('companion')` 确保动态模块被收集。
- 不要把 `build/`、`dist/`、`*.spec` 生成缓存、`.pyc` 或旧版本 EXE 提交到源码；发布前复制成品到 `releases/2.0.0/exe/叁拾英语.exe`，更新 SHA256SUMS。
- 如果换机器重打：PyInstaller 产物与 Python/系统 DLL 有关，应在同一架构的 Windows 重新生成并重新记录哈希；不要声称旧哈希适用于新二进制。
- 若更新品牌图标，必须重新打包 EXE，仅修改仓库里的 `.ico` 不会改已有 EXE 资源。

### 构建后的冒烟（使用隔离数据，不动个人记录）

```powershell
$root = Join-Path $env:TEMP "sanshi-release-smoke"
$env:LOCALAPPDATA = Join-Path $root "local"
$env:ENGLISH_COMPANION_MATERIALS = Join-Path $root "materials"
New-Item -ItemType Directory -Force -Path $env:LOCALAPPDATA, $env:ENGLISH_COMPANION_MATERIALS | Out-Null
& .\releases\2.0.0\exe\叁拾英语.exe --no-browser
```

**为什么隔离整个 `LOCALAPPDATA`：** 打包版的 `desktop.py` 在启动时会用应用自己的 `%LOCALAPPDATA%\EnglishCompanion\data\learning.sqlite3` 覆盖 `ENGLISH_COMPANION_DB`，所以只设置后一个变量不能阻止测试写入个人学习记录。请在新的 PowerShell 窗口中运行上述测试，结束后关闭该窗口即可恢复原环境；不要把临时 `local` 目录当作你的真实学习数据。此方式在 2.0.0 的真实打包 EXE 上验证过：启动只创建临时目录下的学习库与日志。

1. 确认出现新名称控制窗与新图标，新图标在任务栏/标题栏可见；浏览器能打开首页，侧栏为书法“叁”新标。
2. 用隔离数据库验证：首页就绪 -> 短诊断可进入/作答或跳过 -> 开始学习日 -> 词汇/语法块可交互 -> `/api/home` 返回当前品牌版本信息且无 500。
3. 关闭页面并退出控制窗，检查无残留监听；或者对后台测试进程使用独立端口并显式结束。不要把 smoke 用的临时库交回用户。
4. 核对 `Get-FileHash .\releases\2.0.0\exe\叁拾英语.exe -Algorithm SHA256` 与 SHA256SUMS 一致。自动化测试并不替代真实 Windows EXE 冒烟。

## 6. 发布物与版本治理

- `VERSION` 为 `2.0.0`。`source/2.0.0` 是可运行源码，`releases/2.0.0` 是 2.0.0 的发布快照（EXE、配套 Skill、哈希与说明）。`source/2.0.0/docs/screenshots` 是隔离演示环境的真实界面，不是手绘样式稿。
- 修改同步到 `main` 前先跑全套测试、构建新 EXE、更新 SHA256SUMS 与发布说明。Git 标签可选 `v2.0.0`。
- `LICENSE` 为保留所有权利声明，不是开源许可证；不要替用户改选开放许可证。第三方 Python 包和字体各自遵循其许可证；本仓库再分发主要是程序包/截图/原创内容。

## 7. 当前边界（不要用界面文案夸大）

- 核心离线功能：诊断、目标与计划、词汇、语法微课/选择与少量随堂变式、阅读、完形、翻译、规则写作初评、复习、口语录音回放与手工转写、本地文字角色扮演、档案。
- 口语**不评价真实发音/流利度/口音**，不自动转写录音；AI 只对用户确认提交的文字给建议。
- 本地写作规则只检测明确模板；不把“未发现模式错误”说成篇章完美或考试高分。
- 不承诺两个月到完整考研水平，不保证分数/证书。阅读语料与课程是补充短练，不替代用户原书。
- 当前正式发布平台 Windows；`assets/sanshi.icns` 已备好但 macOS 未在本轮打包验证。
- AI 可选，密钥只在本机、发送前明确确认；对第三方服务不支持的参数不强行发送；失败保留所有本地记录与已有批改。

## 8. 常见维护入口

| 要查/改什么 | 先看 |
| --- | --- |
| 用户如何安装、每天怎么学、记录在哪 | [docs/USER_MANUAL.md](docs/USER_MANUAL.md) |
| 产品逻辑、导航状态、品牌规范、数据与算法 | [docs/DESIGN.md](docs/DESIGN.md) |
| 哪些注释删了、哪些拿不准保留 | [docs/COMMENT_AUDIT.md](docs/COMMENT_AUDIT.md) |
| 2.0.0 验收、哈希、已知边界 | [../../releases/2.0.0/RELEASE_NOTES.md](../../releases/2.0.0/RELEASE_NOTES.md) |
| 图标 | [scripts/generate_icons.py](../../scripts/generate_icons.py), `assets/`, `static/site.webmanifest` |
| 桌面启动与数据路径 | `desktop.py` 的 `app_home/configure_data/main`，`app.py` 的 `default_data_path/default_materials_dir` |
