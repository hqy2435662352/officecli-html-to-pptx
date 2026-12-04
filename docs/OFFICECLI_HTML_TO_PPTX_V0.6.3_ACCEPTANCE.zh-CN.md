# Product 0.6.3 画布编辑验收

这份指南使用已安装的 Workbench 和随 wheel 发布的验收资源。验收会生成可编辑的 PowerPoint 文件、Evidence Bundle 和逐页视觉复核记录。

## 复制验收文件

在有写入权限的工作目录中执行下面的 Python 命令。HTML 和替换图片会被复制到同一个文件夹，方便 Workbench 读取图片。

下面的资源复制命令适用于 Bash。输出目录需要是新目录。

    python - <<'PY'
    from importlib.resources import files
    from pathlib import Path

    resources = files('officecli_html_to_pptx').joinpath('assets', 'v0_6_3')
    destination = Path('officecli-0.6.3-acceptance')
    destination.mkdir(exist_ok=False)

    for name in ('public_corpus.html', 'package-inspected.png'):
        destination.joinpath(name).write_bytes(resources.joinpath(name).read_bytes())
    PY

Windows PowerShell 可使用同一个 Python 包资源接口。命令会新建输出文件夹，如果该文件夹已存在会停止，避免覆盖已经修改的 HTML。

    python -c "from importlib.resources import files; from pathlib import Path; r=files('officecli_html_to_pptx').joinpath('assets','v0_6_3'); d=Path('officecli-0.6.3-acceptance'); d.mkdir(exist_ok=False); [d.joinpath(n).write_bytes(r.joinpath(n).read_bytes()) for n in ('public_corpus.html','package-inspected.png')]"

需要 Python 环境、已安装的 officecli-html-to-pptx wheel、可运行的 OfficeCLI 和可启动的 Chromium。可以先运行下面的命令检查本机环境。

    officecli-html-to-pptx doctor --json

## 打开画布

    officecli-html-to-pptx workbench officecli-0.6.3-acceptance/public_corpus.html

顶部显示文件名和保存、检查、导出状态。通过左侧缩略图或画布工具栏的页码菜单切换页面。画布支持 50% 到 125% 缩放和「适应画布」。选中对象后，点「定位源码」会打开下方源代码并高亮对应行。可在同一区域切换「修改差异」「检查结果」和「导出记录」。

点击「检查」会检查整份稿件。遇到阻止导出的问题，下方会显示原因和修改办法。点击结果中的页码可前往相关幻灯片，点击「定位源码」可打开对应行。原始报错在「技术详情」中。修改草稿后再次检查，即可看到新结果。

## 验证编辑行为

在第 1 页选中“简单文字”文本。拖动它并用箭头键微调位置。选中后用角部控制柄调整大小，用上方旋转控制柄旋转形状或图片。缩放画布后再操作一次，并用 Escape 取消其中一个未保存的手势。

打开 `examples/demo.html` 的副本，拖动封面标题，再拖第 2 页左栏正文的文字或选框边缘。文字应跟随鼠标，右栏应保持原位。松手后可用方向键微调。拖动中按 Esc 可恢复到起点。

在“简单文字”上双击进入原位编辑。对于换成两行的文本，进入编辑、从末尾删到一行、清空后重新输入时，首行文字应保持在原处，选框应覆盖可见文字。输入后直接点框外，核对文字已写入草稿。也可按 Enter 结束编辑，按 Escape 取消尚未提交的输入。在右侧对象属性中修改颜色，点「应用到草稿」，再选中下方同类文字，核对局部样式的作用范围。单个属性可以在应用前取消。双击复杂段落中的任意文字，拖选几个字，点击画布工具栏的 B 或 I，也可按 Ctrl+B / Ctrl+I（macOS 用 ⌘）。依次点击两种格式后核对选区和草稿，再直接点画布空白处，核对格式仍然存在。逐步撤销、重做，保存、检查并构建，核对生成的 PPTX 中对应字符的粗体和斜体。

选择“抽检完成”矩形，在画布工具栏点「复制对象」，确认副本位于原对象右下方 24 个画布像素。撤销后再重做，然后选中副本执行「删除对象」。选中带辅助说明引用的“有 HTML 引用的状态框”，查看复制和删除受限的原因。

选择“本批次包装箱”图片并点「替换图片」，选择同目录的 package-inspected.png。继续用拖动或大小控制柄调整图片。图片导入会检查 MIME 类型和 10 MiB 解码数据上限。

切到第 2 页，选中合并表格中的“批次 A-203：已抽检”锚点，检查器应将它识别为合并区域拥有者。再选择图表。图表预览以语义摘要显示类别、系列、数值和支持的图表选项。第 2 页 SVG 是依据同一验收图表数据绘制的静态参考，用于视觉复核，不能据此声称预览与生成的 PowerPoint 图表逐像素一致。

本地开发版的柱形图、条形图和折线图支持编辑轴标题。可将「分类轴标题」从“物料”改为“包装材料”，点「应用到草稿」。也可以清空「数值轴标题」后应用，保留原有数值格式。保存并构建后，在证据目录的 `readback.json` 中检查图表对象的 `chart` 字段。

切到第 3 页，选中客户专用说明区域。检查器应显示它是一个显式的本地视觉回退，内部文字不能单独编辑。

## 保存和检查交付文件

完成编辑后点「保存 HTML」，再点「检查」。保存后的源文件与当前草稿一致且通过契约检查时，可以点「导出 PPTX」。「导出记录」列出本次会话的各个版本。早期 0.6.3 工作台将这两个入口显示为「构建新版本」和「构建记录」。点对应版本的「打开 PPTX」可用默认演示软件查看，点「在文件管理器中定位」可找到该文件。查看最新生成的文件时，可按 Alt+Shift+O 打开，或按 Alt+Shift+F 定位。macOS 上使用 Option 代替 Alt。在输入框中编辑时，快捷键让给编辑器。状态为「待视觉复核」时，可以继续下面的逐页核对。

构建后检查 Workbench 显示的 Artifact Pair 路径。证据目录中的 readback.json 记录生成的原生文字、形状、图片和图表对象。确认文字、形状、图片的位置及旋转属性符合编辑结果，图片内容对应替换图，再查看 validate.json、issues.json、comparisons/、visual-review.json 和 Gate 3 逐页结果。

逐页复核对照图并在 visual-review.json 中记录检查结果后，运行下面的命令完成最终检查。

    officecli-html-to-pptx finalize /path/to/revision.evidence --json

最后用 PowerPoint 或兼容的桌面应用打开生成的 PPTX，确认文本和形状仍可编辑、图表为原生图表、图片内容和对象位置符合预期。

记录本次安装和验收结果时，可参考[语料验收记录](../tests/fixtures/v06_03_public_corpus.acceptance.md)。
