# officecli-html-to-pptx V0.6.3 部署与使用指南

## 交付范围

本工作树包含 Product 0.6.3 源码和 wheel 打包配置。构建客户试用 ZIP 时，
发布包应包含：

- `core/officecli_html_to_pptx-0.6.3-py3-none-any.whl`：Python Core Product；
- `plugins/officecli-html-to-pptx/`：skills-only Codex Plugin；
- `.agents/plugins/marketplace.json`：本地 Plugin marketplace 清单；
- 本部署与使用指南、README 和 MIT License。

上述 Core/Plugin ZIP 不内嵌 Python、Node.js、OfficeCLI、Chromium 或 Python 第三方依赖。
部署机器需要能够从获准的软件源安装这些依赖。

## 浏览器工作台的离线桌面分发

页幕 Yemu 用于编辑 HTML 幻灯片，导出可编辑的 PPTX。Ubuntu Desktop 26.04 AMD64 试用包使用 HTML/CSS/JavaScript 工作台和 Python/OfficeCLI 导出引擎，升级时复用原有菜单标识和草稿目录。[架构决策](docs/adr/0041-distribute-the-existing-browser-workbench.md)

### 打开软件与样稿

1. 将 `Yemu-0.6.3-pilot.12-ubuntu26.04-amd64.tar.gz` 解压到个人目录中打算长期保留的位置。双击文件夹里的 **Yemu** 即可注册 **页幕 · HTML → PPTX** 的菜单入口。直接启动会尝试打开上一次成功打开的本地 HTML。首次使用或原文件已移动、已删除、暂时无法打开时，系统会显示文件选择器。在窗口内按 **Ctrl+O**，或右键应用图标选择「打开其他 HTML…」，可在新窗口打开另一份稿件。升级时解压新版并双击一次，或运行新版的 `Yemu --register`。菜单和收藏通过当前账号的 `$XDG_DATA_HOME/officecli-slides/current` 链接启动应用并读取图标（默认位于 `~/.local/share/`）。移动整个程序目录后，再从新位置双击一次即可更新入口。
2. 将整个 `examples` 文件夹复制到自己的文档目录，打开其中的 **三页样稿.html**，同目录的 PNG 是样稿素材。在画布中改稿，点「保存 HTML」「检查」，然后点「导出 PPTX」。
3. 每次成功构建会在原稿旁的隐藏目录 `.officecli-workbench` 内写入新版本，例如 `三页样稿-r01.pptx`。在工作台中点击定位图标可打开文件管理器。相邻的同名 `.evidence/comparisons/` 目录包含逐页对比图。直接打开 PPTX 使用系统已关联的演示软件。
4. 待恢复的草稿存放在当前账号的 `$XDG_STATE_HOME/officecli-slides/recovery/`，默认在 `~/.local/state/` 下。重新打开同一原稿后可选择“恢复草稿”。保存后才会写回原稿。
5. 在 `0.6.3-pilot.4` 中，拖动页面栏右边、对象属性栏左边或底部标签栏上方的分隔线可调整相应面板。双击分隔线恢复该处默认值，键盘用户可用方向键微调、用 Enter 恢复。尺寸保存在当前账号的 `$XDG_STATE_HOME/officecli-slides/layout/` 中，其他稿件也会沿用。在小屏单列布局中，底部标签面板仍可上下调整。

从 Dock 右键关闭有未保存修改的稿件时，页幕会将窗口带到前台，供你选择「保存并关闭」「不保存并关闭」或「继续编辑」。已保存的稿件可直接关闭。

点击画布上方的「页面背景」可以给当前页选择纯色，或调整双色线性渐变的起始色、结束色和角度。这类渐变会导出为 PowerPoint 原生页面背景。遇到径向、多色标或带透明度的渐变，点击检查结果中的「修改第 N 页背景」，选择替代背景，再点击「应用背景」。

双击画布上的文本框，选中文字后点 **B** 或 **I** 即可把格式应用到草稿。继续点另一种格式可叠加到同一选区。输入文字后点框外、按 Enter 或点「完成」都能结束编辑。Esc 取消尚未提交的输入，已应用的格式可以逐步撤销。点「保存 HTML」后才写回原稿。

从 `0.6.3-pilot.5` 起，桌面窗口成功打开后会把原稿路径记在当前账号的 `$XDG_STATE_HOME/officecli-slides/last-document`。取消选稿或打开失败会保留上一条记录。升级后首次启动时，若尚无这条记录，页幕会尝试使用旧版在 GTK 文件选择器中留下的最近一次选稿。

### 首包中的运行时

- **显示窗口**使用标准 Ubuntu Desktop 随系统提供的 GTK 3、WebKitGTK 4.1 及其 Python GObject 绑定。用户无需自行配置解释器。桌面默认 AppArmor 策略会阻止用户目录内的 Chromium 创建交互窗口，试用版使用打开沙箱的 WebKitGTK 显示同一份编辑器。[窗口与文件选择器](packaging/ubuntu/window.py)
- **转换与截图**使用包内的 CPython 3.12.16、Node 22.23.5、OfficeCLI 1.0.151、Playwright 1.62.0、开源 Chromium 151.0.7922.0（快照 1654422）和 Noto Sans CJK 常规、粗体字。桌面引擎核对 Chromium 可执行文件摘要，OfficeCLI 截图只检索包内工具。常规 CLI 继续使用 Playwright 修订 1234。独立的 LibreOffice/PDF 转 PNG 辅助函数可通过 Python 可选依赖 `officecli-html-to-pptx[compare]` 安装 PyMuPDF。[运行时检查](src/officecli_html_to_pptx/runtime.py) · [来源与 SHA-256](packaging/ubuntu/inputs.json)
- **构建机**使用 Linux x86_64、Python 3.11+、uv、C 编译器、curl、tar、unzip、zstd 和 dpkg-deb，以及 Chromium 的系统依赖。在项目根目录执行以下命令。首次构建从上游准备锁定的输入，构建结果写入 `dist/desktop/`。压缩包内的 `notices/` 包含组件声明和输入清单。[装配脚本](packaging/ubuntu/build.py)

```bash
python3 packaging/ubuntu/build.py
(cd dist/desktop && sha256sum -c ./*.sha256)
```

### GitHub Actions 与安装包

| 顺序 | 目标 | 原生 runner | 建议试用产物与验收重点 |
| --- | --- | --- | --- |
| 1 | Ubuntu Desktop 26.04 AMD64 | `ubuntu-26.04` | `.tar.gz` 应用目录，附可从文件管理器启动的用户级安装入口，注册到用户应用菜单。在干净桌面验证中文字体与图形库。 |
| 2 | macOS Apple Silicon | `macos-15`（ARM64） | `.app` 装入 `.dmg`。使用 AppKit 和系统 WebKit。试用包附带原生导出引擎，使用本地签名。 |
| 3 | Linux ARM64 | `ubuntu-26.04-arm` | ARM64 `.tar.gz`，在原生 ARM64 Ubuntu 桌面验证浏览器、Python 扩展、OfficeCLI 与中文输出。 |
| 4 | Windows x64 | `windows-2025` | 用户级离线安装 `.exe`，提供开始菜单入口。在 Windows 客户端普通账号上验证中文路径、缩放、文件打开和成品定位。 |

这些 runner 标签对应当前 GitHub 提供的架构。Windows Server runner 和 Linux CI 镜像用于装配和冒烟，每份发布件还需在承诺支持的目标桌面验收。[GitHub runner 清单](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) · [项目的平台准入标准](docs/adr/0031-admit-linux-as-a-validated-build-platform.md) · [Apple 分发说明](https://developer.apple.com/documentation/xcode/packaging-mac-software-for-distribution)

工作流支持手动触发 Ubuntu AMD64 构建，解包后运行实际窗口内的两次导出和草稿恢复检查。只有私有仓库的运行会上传试用压缩包，保留七天。此次交付通过本地文件完成。将来发布公开桌面版本前，应先让现有 PyPI 工作流排除桌面标签。[桌面工作流](.github/workflows/desktop-pilot.yml) · [现有 PyPI 工作流](.github/workflows/publish.yml)

### macOS Apple 芯片试用包

双击 `Yemu-0.6.3-pilot.1-macos-arm64.dmg`，把 `Yemu.app` 拖到“应用程序”，并把“样稿”文件夹复制到“文稿”等可写目录。第一次启动时选择 HTML，之后会尝试重开上次的稿件。按 ⌘O 可以打开其他稿件。工作台的「保存 HTML」「检查」和「导出 PPTX」与 Ubuntu 版相同。成品和对比图在原稿旁的 `.officecli-workbench` 目录，可从导出记录在访达中定位。

应用要求 macOS 15 或更高版本和 Apple 芯片。它随包提供 ARM64 版 OfficeCLI、Python、Node 和开源 Chromium，中文使用系统字体。macOS 桌面包有独立的运行环境检查，独立安装的命令行工具仍沿用原平台范围。应用使用 ad-hoc 签名，小范围试用时若系统拦截，请先核对 SHA-256 和来源，再通过系统设置里的「隐私与安全性」确认打开。公开分发还需 Developer ID 签名和 Apple 公证。

在 Apple Silicon Mac 上运行 `python3.12 packaging/macos/build.py` 生成磁盘映像。运行 `python3.12 packaging/macos/smoke.py <DMG 路径> <新的验收目录>` 挂载磁盘映像并验证打包后的应用。在私有构建仓库手动运行工作流时，安装包和验收文件分别保留七天。[打包脚本](packaging/macos/build.py) · [macOS 工作流](.github/workflows/macos-pilot.yml)

2026-12-04，`pilot.1` 在 macOS 15.8.2 ARM64 上完成试用验收。从 DMG 复制出的应用可通过访达打开和重开稿件。在禁止外网的条件下，测试通过画布选中样稿图表，在属性面板修改纵轴标题，保存 HTML 并先后导出两版三页 PPTX。两版均保留合并单元格、原生图表与系列数据，且可在访达定位成品。样稿第 2 页导出后的柱形绘图区比 HTML 参考图高，逐页对比图可用于正式复核。[样稿及已有图表复核记录](tests/fixtures/v06_03_public_corpus.acceptance.md)

### 首包验收

2026-12-03 在新的 Canonical Ubuntu Desktop 26.04.1 AMD64 虚拟机上验证了 `0.6.3-pilot.1`。虚拟机启动时只有回环接口，UID 1000 的用户从只读共享盘拷入整包，解压在包含中文和空格的目录。首次通过图形文件选择器打开三页 HTML，再从应用菜单打开稿件。环境检查通过，中文字体匹配包内的 Noto Sans CJK。构建、恢复草稿和定位文件均未安装额外软件。虚拟机使用系统文件管理器定位 PPTX，成品用独立 Open XML 读回验证。本机的文件关联成功调起 LibreOffice Impress 打开第二版，两版都通过 Impress 渲染为三页并读回中文标题。[端到端验证脚本](packaging/ubuntu/smoke.py)

两次导出各有三页和三张对比图。编辑器将图表数值轴标题从“数量”保存为“抽检数量（件）”，第二次导出保留了第一份文件。两版的幻灯片 XML（解析关系 ID 后）、图表 XML 和内嵌图片均与原工作台对应基线一致。以每个像素的亮度差大于 8/255 计，干净镜像上的第 1、2 页分别有约 0.18%、0.08% 的像素不同，第 3 页逐像素一致。正式逐页复核仍按原工作流进行。[三页样稿](tests/fixtures/v06_03_public_corpus.acceptance.md)

首包 `0.6.3-pilot.1` 约 454 MiB，同机两次装配得到相同的 SHA-256：`420b62876075c80ccec19d7d4afd10afd1a7f29c0be2be2705d1728bd644e8f3`。本地交付目录 `dist/desktop/验收/` 包含两份 PPTX、两套证据、桌面截图及像素比较结果。

`0.6.3-pilot.2` 的启动文件注册为 **页幕 Yemu**。当时在 Ubuntu 本机验证了启动文件替换、中文和空格路径下的窗口启动，以及同一份三页稿的两次导出和草稿恢复。

`0.6.3-pilot.3` 的菜单项为 **页幕 · HTML → PPTX**。幕面中央的 `</>` 表示 HTML 源稿，窗口中的「保存 HTML」与「导出 PPTX」标明两种文件操作。此包的校验文件与压缩包同名，扩展名为 `.sha256`。[图标原稿与尺寸预览](branding/README.zh-CN.md)

从旧试用版升级时，需在原登录会话的「显示应用」网格中核对名称和图标。本机 GNOME 50.1 曾在启动文件更新后继续显示「OfficeCLI 幻灯片」。临时移出该应用的启动文件，等网格移除旧条目后再原样放回，当前会话即读回「页幕 · HTML → PPTX」。桌面的图标加载器也成功读取了新版 `</>` 图标。

## 环境要求

- 支持的操作系统（二选一）：
  - Windows 10 或 Windows 11；
  - Linux。已通过验收的是 WSL2 上的 Ubuntu 24.04；其他发行版和原生安装尚未验证，
    请先按「Platform Acceptance Track」跑一遍完整流程再投入使用；
- Python `>=3.10,<3.15`，推荐 Python 3.12；
- Node.js `>=20,<23`；
- OfficeCLI `>=1.0.151`，且 `officecli` 命令已加入 `PATH`；
- Playwright `1.62.0` 及其 Chromium revision `1234`；
- 如需 Agent 工作流：支持 Plugin marketplace 的 Codex Desktop/CLI。

OfficeCLI、Python、Node.js 和 Codex 的安装来源由部署方管理。本产品只检查环境，
不会自动安装、升级或改写系统配置。

`capabilities --json` 会同时给出 `platform`（当前运行平台）与
`supported_platforms`（本构建支持的平台），据此判断"此处是否受支持"。

## 安装 Core Product

在构建后的 ZIP 解压目录中打开 PowerShell：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install .\core\officecli_html_to_pptx-0.6.3-py3-none-any.whl
.\.venv\Scripts\python.exe -m playwright install chromium
```

上述 `pip install` 会从当前配置的 Python package index 获取 wheel 声明的第三方
依赖。离线部署时，请由部署方另行准备获准的内部镜像或依赖缓存。

先验证运行时：

```powershell
.\.venv\Scripts\officecli-html-to-pptx.exe capabilities --json
.\.venv\Scripts\officecli-html-to-pptx.exe doctor --json
```

只有 `doctor` 返回 exit code `0` 且 JSON `status` 为 `PASS` 时才继续构建。
OfficeCLI 低于 `1.0.151`、Playwright/Chromium 不匹配、Node.js 或路径缺失都会返回
exit code `2` 和可操作的诊断。

## 在 Linux 上部署

安装步骤与 Windows 相同，只是路径不同：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install ./core/officecli_html_to_pptx-0.6.3-py3-none-any.whl
.venv/bin/python -m playwright install --with-deps chromium
.venv/bin/officecli-html-to-pptx capabilities --json
.venv/bin/officecli-html-to-pptx doctor --json
```

Linux 上有三个前置条件，**都不会让 `doctor` 报错**，但每一个都会让构建失败或产出错版：

### 1）不要以 root 运行

产品启动 Chromium 时不传 `--no-sandbox`，而 Chromium 拒绝以 root 运行且不加该参数。
请用普通用户执行，不要 `sudo`。

### 2）先激活虚拟环境

`build` 的最后一步会用 OfficeCLI 渲染 PPTX 对比图，而 OfficeCLI 自行寻找无头浏览器：
它需要一个 **`PATH` 上带 Playwright 的 `python3`**，或一个系统级
`chromium` / `google-chrome` / `chromium-browser`。

激活虚拟环境即可满足（这也正是 Windows 侧要求"在已激活虚拟环境的终端中启动"的原因）：

```bash
source .venv/bin/activate
```

注意两点：

- `CHROME_PATH` 不被识别，设它没有用；
- OfficeCLI 会为每个文档常驻一个 resident 进程，**并把"找不到浏览器"的结果缓存下来**。
  所以如果在修复环境之前已经失败过一次，需要先结束该 resident
  （`pkill -f __resident-serve__`）再重试，否则修好环境也仍然失败。

### 3）安装 Author HTML 声明的字体（最重要）

产品在**构建机**上用 Chromium 测量文本，再据此设定 PPTX 里文本框的宽高。如果构建机
没有该字体，Chromium 会替换字体，框尺寸就按替换字体的度量算出来——**PPTX 里字体名
是对的，尺寸却是错的**，表现为标题折行、文字压住其它元素等可见错版，而 `doctor` 依然
报告 `PASS`。

因此构建机需要安装 Author HTML 声明的字体族，并且**字重字面也要齐**。例如
`font-weight:900` 需要该字体族真的提供 Black 字面（如 `Arial Black`），否则会退到
Bold，度量随之改变。字体来源与授权由部署方按自身许可方式解决。

## 安装 Codex Plugin

ZIP 根目录本身是一个本地 marketplace。使用支持 Plugin marketplace 的 Codex CLI：

```powershell
codex plugin marketplace add "<ZIP解压目录>"
codex plugin add officecli-html-to-pptx@officecli-v063-local
```

安装后新建一个 Codex 任务，使新 Skill 被重新发现。Plugin 只提供
`build-a-pptx-with-html` 工作流，不包含 Core Product；运行 Codex 的进程必须能够
找到上一步虚拟环境中的 `officecli-html-to-pptx.exe`。最简单的做法是在已激活
该虚拟环境的终端中启动 Codex：

```powershell
.\.venv\Scripts\Activate.ps1
codex
```

如果目标 Codex 版本没有 `codex plugin marketplace` 命令，请先升级到组织批准的
支持 Plugin marketplace 的版本，不要直接修改 Codex 内部缓存。

## Agent 使用方式

在新的 Codex 任务中提供现有 HTML、视觉参考图或内容 brief，并明确要求使用
`build-a-pptx-with-html`，例如：

```text
使用 build-a-pptx-with-html，把 D:\work\proposal.html 构建为新的可编辑 PPTX，
输出到 D:\work\proposal.pptx，并完成证据检查和视觉审查。
```

Skill 会执行 Contract-first 工作流：

```text
Candidate HTML
  -> check
  -> build
  -> PPTX + Evidence Bundle
  -> Visual Review
  -> finalize
```

若目标 PPTX 或同名 `.evidence` 目录已经存在，产品会拒绝覆盖。请使用新文件名；
Agent 的自动修订使用 `-r01`、`-r02` 等后缀。

## Product 0.6.3 Workbench and Inspector

The `workbench` command is the sixth public command and is the installed
source-authoritative authoring loop. The Inspector exposes only source-mapped
Contract 1.3 fields: one simple text leaf/run; Shape geometry, solid fill,
border, opacity and simple text; Picture data-image replacement (maximum 10 MiB
decoded bytes) and `object-fit`; merged Table anchor-cell text/fill; and
ChartSpec title, category labels, series names/values/colors and supported
presentation fields. All five chart families are supported; category charts
allow one to three series, while pie and doughnut allow one. Preview displays
chart semantics from the same inert ChartSpec; it does not promise PowerPoint
pixel parity. `capabilities --json` publishes this boundary and exclusions.

```powershell
$tool = ".\.venv\Scripts\officecli-html-to-pptx.exe"
& $tool workbench "D:\work\proposal.html" --no-browser --json
```

The startup envelope reports a loopback URL, an unguessable session token, the
resolved source path and its loaded SHA-256. The bundled wheel contains the
complete editor/Preview UI in the Python package; it has no CDN, remote font,
runtime npm installation, or public-network requirement for editing. The
server accepts one resolved source per session, binds to `127.0.0.1`, serves
local resources only below the source directory, and requires the session token
plus same-session ID for mutations.

Preview, thumbnails, source maps, diagnostics, and browser draft state are
derived products. They are not compiler input and are not written into the
source file. Save is an atomic UTF-8 whole-document replacement guarded by the
loaded source SHA; an external disk change returns `CONFLICT` and preserves the
draft. Save may persist a Contract-invalid Candidate. Build Revision is
disabled until the draft SHA equals the disk SHA, no conflict exists, and Check
has returned `PASS` for that exact saved SHA. Build allocates a new target under
the session-owned output root and calls the ordinary `build_author_html`
Artifact Pair workflow.

The normal installed acceptance is:

```text
workbench startup -> edit -> Preview/navigation/source selection -> draft Check
-> conflict-safe Save -> exact-hash Check -> Build Revision -> independent
readback -> validate/issues -> slide-by-slide Gate 3 -> finalize
```

The 0.6.3 wheel includes a deterministic public Workbench corpus and a PNG
used for local Picture Replace. Copy them out of the installed package before
opening the Workbench so both the source and build output are writable:

```powershell
@'
from importlib.resources import files
from pathlib import Path

source = files("officecli_html_to_pptx").joinpath("assets", "v0_6_3")
target = Path("workbench-acceptance")
target.mkdir()
for name in ("public_corpus.html", "package-inspected.png"):
    (target / name).write_bytes(source.joinpath(name).read_bytes())
'@ | .\.venv\Scripts\python.exe -
.\.venv\Scripts\officecli-html-to-pptx.exe workbench .\workbench-acceptance\public_corpus.html
```

The [installed acceptance guide](docs/OFFICECLI_HTML_TO_PPTX_V0.6.3_ACCEPTANCE.zh-CN.md)
gives the walkthrough and edit order. The workflow covers Move, Resize, Rotate, one direct text
edit, picture replacement, a safe Duplicate/Delete example, Undo/Redo, explicit
Save, Check, and Build Revision. Inspect the resulting PPTX and Evidence Bundle
from the output path reported by the Workbench. The corpus covers the complex
text and object-reference cases that stay read-only, existing Table/Chart
Inspector selection, and localized fallback. Chart Preview represents the
ChartSpec semantics and does not claim pixel-for-pixel PowerPoint output.

The #49 tracked Inspector corpus is `tests/fixtures/v06_02_inspector_corpus.html`;
it covers a real editable text leaf and shared-class override, native Shape,
bounded data Picture, merged Table anchor and covered cell, every chart family
and allowed series cardinality, and a localized-fallback object shown
read-only. The #44 regression corpus and conflict/recovery/security cases stay
at `tests/fixtures/v06_01_workbench_corpus.html` and
`tests/fixtures/v06_01_workbench_scenarios.md`. Mixed-run replacement,
shared class-rule editing, table/chart structure changes, existing-PPTX
editing, remote collaboration, and editor-specific export remain outside
Product 0.6.3.

## 直接使用 CLI

```powershell
$tool = ".\.venv\Scripts\officecli-html-to-pptx.exe"
& $tool capabilities --json
& $tool doctor --json
& $tool check "D:\work\proposal.html" --json
& $tool build "D:\work\proposal.html" "D:\work\proposal.pptx" --json
& $tool finalize "D:\work\proposal.evidence" --json
```

`build` 成功时返回 exit code `0` 和 `VISUAL_REVIEW_REQUIRED`。这表示 PPTX 与证据包
已生成，但仍需逐页检查 `.evidence\comparisons\slide-*.png`，填写
`visual-review.json` 后再执行 `finalize`。不要把 `VISUAL_REVIEW_REQUIRED` 当成最终
视觉验收通过。

最终结果：

- `PASS`：没有视觉发现；
- `PASS_WITH_FINDINGS`：只有不阻断交付的 minor findings；
- `REVISION_REQUIRED`：存在 major finding，需要修改 Author HTML 并生成新的
  Artifact Pair。

## 输出结构

对 `proposal.pptx`，产品同时创建：

```text
proposal.pptx
proposal.evidence/
  contract.json
  capabilities.json
  runtime.json
  manifest.json
  readback.json
  native-evidence.json
  validate.json
  issues.json
  result.json
  visual-review.json
  comparisons/
    slide-001.png
    ...
```

交付时保留整个 PPTX/Evidence Pair，不要只复制 PPTX，也不要混用不同 build 的
PPTX、JSON 或 Comparison Image。

V0.5.3 的 tracked public corpus 是
`tests/fixtures/v05_03_public_corpus.html`，固定四页：contained CSS effects、
inline SVG、两个不重叠的 localized regions，以及组合原生 text/table/shape/
chart 和一个 rasterized region 的业务页。每个
`data-pptx-rasterize="localized"` 都是一个 atomic visual object；其全部
descendants 不会再被 generic lowering。V0.5.2 chart corpus、V0.5.1 corpus
和 V0.4 projection corpus 仍是独立的回归资产，不进入 V0.5.3 localized
fallback gate 或能力计数。
完成发布验收时必须执行
`capabilities -> doctor -> check -> fresh build -> independent readback ->
validate/issues -> four-slide semantic Gate 3 -> finalize`；authored/compiled/
readback chart counts 必须一致，OfficeCLI validation PASS、issues zero，且
`unsupported`、`unresolved` 和 `material_delta` 必须都是零，minor findings
仍可推导为 `PASS_WITH_FINDINGS`。

## V0.5.3 正式边界

支持：从 Contract 1.3 checked Author HTML 新建 PPTX；保留 V0.5.2 的可编辑
文本框、闭合形状、data-URI 图片、合法矩形合并表格、冻结的文本段落/run
矩阵和 authored native charts，并增加显式 localized visual fallback。

只有大小写敏感的 `data-pptx-rasterize="localized"` 标记会触发该 fallback。
标记节点是 atomic authored object；其 descendants 在 generic discovery 前排除。
捕获使用节点 CSS border box、真正局部隔离渲染和固定 `2 pixels per point`，输出
deterministic PNG picture；区域内文字包含在图片内，不宣称可编辑。首版只接受
静态 HTML/CSS、inline SVG、data URI 和当前策略允许的本地图片；脚本、runtime
canvas、iframe、网络资源、媒体、WebGL、动画、交互态及跨 slide capture 会
fail closed。输出 disposition 固定为 `native`、`rasterized`、`unsupported`、
`unresolved`；后两者以及超界绘制、隔离污染和 material delta 阻止发布。

## V0.5.2 回归基线

支持：从 Contract 1.2 checked Author HTML 新建 PPTX；可编辑的文本框、闭合
形状几何、data-URI 图片、合法矩形 rowspan/colspan 合并表格、冻结的文本
段落/run 矩阵，以及显式 authored 的 native `column`、`bar`、`line`、`pie`
和 `doughnut` charts。图表只接受 `capabilities --json` 发布的严格 JSON
protocol、数据 limits、presentation tokens 和 private doughnut default。

不支持：编辑已有 PPTX、任意网页/CSS、外部图片 URL、chart fallback、
SmartArt、动画、音视频以及 master/layout/theme 的完整保真。未知 chart
field/type、arbitrary Office format strings、authored `holeSize` 和其他
chart families 会在 check/build 前 fail closed。

本包是实验性交付，不承诺向后兼容。出现问题时请保留输入 HTML、完整 Evidence
Bundle、`doctor --json` 输出和产品版本号。

## 常见排查

- `officecli_version_mismatch`：安装或选择 OfficeCLI `1.0.151` 或更新版本；
- `missing_playwright`：确认在同一虚拟环境中安装了本 wheel；
- `missing_chromium` / `chromium_revision_mismatch`：在同一虚拟环境执行
  `python -m playwright install chromium`；
- `unsupported_platform`：当前操作系统尚未通过 Platform Acceptance Track。诊断信息会
  列出受支持的平台；不要通过改代码绕过，先补验收证据；
- `BLOCK` from `check`：按 diagnostics 修复 Candidate HTML，不要绕过 Contract；
- output collision：选择新输出名，不要删除或覆盖已有 Artifact Pair；
- `REVISION_REQUIRED`：根据 major findings 修改 HTML，重新 `check` 和 `build`；
- Linux 上 `build` 在证据阶段以 exit code `4` / `build_failed` 结束，报
  "OfficeCLI did not create screenshot"：OfficeCLI 找不到无头浏览器。激活虚拟环境
  （或装系统 Chromium），结束残留 resident 进程后重试；
- Linux 上 `doctor` 通过但 PPTX 出现折行／重叠：构建机缺字体或缺该字重字面，
  见「在 Linux 上部署」第 3 条。
