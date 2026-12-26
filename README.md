<div align="center">

<img src="docs/readpi-zotero-lockup.png" width="400" alt="Zotero 与 ReadPI 联动"/>

<h1>ReadPI</h1>

<p><strong>从 Zotero 打开论文，对照原文读译文，随手标注并整理笔记。</strong></p>

<p>
  <a href="https://github.com/PiDesign-314/ReadPI/releases/latest">
    <img src="https://img.shields.io/github/v/release/PiDesign-314/ReadPI?label=release" alt="Release"></a>
  <a href="https://github.com/PiDesign-314/ReadPI/releases">
    <img src="https://img.shields.io/github/downloads/PiDesign-314/ReadPI/total?label=downloads" alt="Downloads"></a>
  <a href="https://github.com/PiDesign-314/ReadPI">
    <img src="https://img.shields.io/github/stars/PiDesign-314/ReadPI?style=flat" alt="Stars"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Web-0078D4" alt="Platform">
  <img src="https://img.shields.io/badge/powered%20by-BabelDOC-6f42c1" alt="BabelDOC">
</p>

</div>

ReadPI 把 PDF 翻译、双语阅读和文献管理放在同一个工作区。你可以拖入 PDF，也可以从 Zotero 当前页继续读。[BabelDOC](https://github.com/funstory-ai/BabelDOC) 负责分析版面、重排译文，尽量保留公式和图表。阅读时可以选中文字向 AI 提问，点击回答中的页码回到原文，再把引用和想法整理成笔记。

**当前源码 v1.11.0** · [从源码运行](#从源码运行) · [Zotero 插件 1.4.0](https://github.com/PiDesign-314/ReadPI/raw/refs/heads/main/dist/babeldoc-zotero-1.4.0.xpi) · [更新日志](CHANGELOG.md)

### 选择使用方式

| | Windows 桌面版 | 自托管共享版 |
| --- | --- | --- |
| 打开方式 | 下载 [Windows 发行包](https://github.com/PiDesign-314/ReadPI/releases) 或从源码启动 | 线上网址：https://designpi.me/readpi/app/ |
| 文件与笔记 | 保存在这台电脑的用户目录 | 保存在服务器上，访客凭浏览器 Cookie 返回自己的工作区 |
| Zotero | 服务器地址留空，插件自动查找本机应用 | 填入服务地址和工作区连接码，按需上传选中的 PDF |
| AI 助读 | 可用本机已登录的 CLI 或模型 API | 公网访客使用自己的云端 API，无法调用服务器上的 CLI 或内网模型 |

Windows 下载包的版本以 Releases 页面为准。要使用下列全部功能，请确认应用版本为 **1.11.0**，并安装对应的 Zotero 插件。

### 这一版可以做什么

- **一次选多篇论文**。拖入多个 PDF，或在结果库勾选 Zotero 文献，按顺序翻译。账单页可以查看每篇的 Token 用量、预估费用和预算趋势，支持导出 CSV。费用以服务商实际结算为准。
- **边读边核对**。左右对照原文和译文，按目录跳转，给段落加高亮、手绘下划线或页边批注。手机上可以收起侧栏，点选文字后在底部编辑批注。
- **把译文带回 Zotero**。在文献信息栏查看摘要、标签和笔记。插件可把译文和双语 PDF 加为原条目的子附件，并在已回传的译文上双向同步支持的批注。
- **继续写笔记**。从笔记库直接打开编辑器，插入原文引用或 AI 回答。AI 帮写的修改由你确认后写入，笔记可导出为 Markdown 或 HTML。

[使用说明](使用说明.txt) · [Zotero 配置](docs/ZOTERO-INTEGRATION.md) · [支持语言](https://funstory-ai.github.io/BabelDOC/supported_languages/)

## 界面预览

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/home-dark.png">
    <img src="docs/screenshots/home-light.png" width="88%" alt="ReadPI 首页"/>
  </picture>
</div>

<div align="center">
  <img src="docs/screenshots/reader-dual.png" width="92%" alt="双语对照阅读与批注"/>
</div>

> 演示截图使用公开论文 **Attention Is All You Need**（arXiv:1706.03762），不包含任何用户个人文档；
> 译文、批注和 Zotero 文库为演示数据，仅用于展示排版、阅读、笔记与批注功能。

## 快速开始

### 下载 Windows 免安装版

1. 打开 [Releases](https://github.com/PiDesign-314/ReadPI/releases/latest)，下载
   **`BabelDOC-Studio-Windows-x64.zip`**（不要下载 GitHub 自动生成的 Source code ZIP）。
   > 安装包沿用 `BabelDOC-Studio-*` 文件名，数据目录也继续使用 `BabelDOC-Studio`，这样从旧版本升级不会丢设置、批注和译文。
2. 核对下载来源，将 ZIP 完整解压到有写入权限的目录。包内包含 Python、BabelDOC、依赖、离线模型与字体。
3. 双击 **`Start.bat`**，等待本地服务启动并打开 Edge 或 Chrome 窗口。
4. 上传 PDF，选择翻译服务并填入 API Key（或选择 Google 免费翻译），点击「开始翻译」。

> [!NOTE]
> 如果 Windows 阻止启动，请先核对来源并查看[启动排查说明](docs/SMART-APP-CONTROL.md)。
> 升级时不用自己盯 Releases：ReadPI 启动后会在顶栏提示「有新版本」，点开即可看更新说明并下载
> （见 [检查更新](#检查更新)）。手动更新时先关闭旧程序，把新版本解压到新目录再启动即可；
> 设置、术语库、批注和译文数据与程序目录分开保存。

### 从源码运行

建议使用 Windows x64 和 Python 3.12。在 PowerShell 中运行以下命令，依赖版本与仓库的便携包构建保持一致。

```powershell
git clone https://github.com/PiDesign-314/ReadPI.git
cd ReadPI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-portable.txt
python app.py
```

如只需浏览器界面，在启动命令末尾加 `--server-only`。默认访问 `http://127.0.0.1:8765/`，端口被占用时以启动输出为准。访问 `/api/health` 可以检查版本。

### 使用共享版

打开部署者提供的地址即可使用。**请保留浏览器的站点数据**。清除 Cookie、使用无痕窗口或改用其他浏览器，可能会进入新的工作区。重要文件和笔记请及时导出，只向可信的服务器提交文献和 API Key。

部署者可通过环境变量 `READPI_MULTIUSER=1` 开启多工作区模式，并用 `--server-only` 启动。该开关只管理工作区，无法代替登录或访问控制。服务保持监听回环地址。对外提供访问前，请在可信反向代理上完成以下配置。

- 使用 HTTPS 和访问控制。子路径部署时剥离转发前缀，将会话 Cookie 的 Path 限定在对应路径，并设置 Secure。
- 覆盖客户端传入的 `X-Real-IP` 和 `X-ReadPI-Public`。公网入口将后者固定为 `1`，确保访客不会被识别为受信任的私网所有者。
- 公网入口禁止转发应用的 `/api/admin/` 和 `/api/google/` 路径。验证访客与所有者的数据隔离后再开放访问。

同一实例一次处理一篇翻译任务。批量队列保存在内存中，服务重启后需重新提交未完成的任务。

### 第一次翻译

1. 拖入一份或多份 PDF。
2. 在「翻译设置」摘要里直接选择服务、模型、源/目标语言、双语版式和术语库。
3. 选择商业 API 时，点「更多」填入 API Key；选择 Google 免费翻译或 Ollama 时无需 Key。
4. 点击「开始翻译」。完成后可直接进入内置阅读器，或到「结果库」查看归档文件。

<div align="center">
  <img src="docs/screenshots/work-inline.png" width="88%" alt="上传后的工作区"/>
</div>

### 检查更新

桌面版 ReadPI 会在启动时自动检查一次新版本，发现更新时直接在窗口里提示，不用自己去 GitHub 比对版本号：

- **顶部提示**：发现新版本时，顶栏右侧会出现「有新版本 vX.Y.Z」按钮；没有新版本时它不占位置。
- **看更新说明**：点开提示会显示「当前 vA.B.C → 最新 vX.Y.Z」、发布日期和这一版的更新说明；
  说明较长时可以跳到 GitHub 查看完整内容。
- **下载或打开下载页**：
  - **下载更新**：把更新包下载到系统「下载」文件夹，下载过程中显示进度；带 `.zip.sha256`
    校验文件的版本会在下载完成后自动核对 SHA-256，不一致会删除文件并提示重试。
  - **打开下载页**：跳到 GitHub Releases，手动下载 `BabelDOC-Studio-Windows-x64.zip` 和校验文件。
- **跳过与稍后**：不想升级这一版可以点「跳过此版本」，之后不再为同一版本提示；点「稍后提醒」
  只关闭弹窗，顶部提示会保留。
- **设置里的开关**：首页右上角的「翻译设置」（工作区里也可以点「更多」）打开设置面板，最下方的
  「检查更新」区域有「当前版本」「检查更新」按钮和「自动检查更新」开关。关掉开关后启动不再自动
  检查，仍然可以随时手动点「检查更新」。
- **离线不影响翻译**：没有网络、GitHub 访问不了或请求被限流时，只会轻提示一句「无法检查更新」，
  不弹错误框、不阻塞启动，翻译和阅读都不受影响。

> [!NOTE]
> 只有**已发布**的正式版本会被推送：还在草稿状态或标记为预发布的版本，应用里看不到。
> 检查失败的结果只缓存约 10 分钟，网络恢复后再点一次「检查更新」即可。下载完成后把 ZIP
> 解压覆盖到原程序目录就完成升级；设置、术语库、批注、笔记和译文都保存在
> `%APPDATA%\BabelDOC-Studio`，不会被覆盖。

## 功能与高级选项

### 翻译与版式

- **保留原始结构**：公式、图表、双栏、脚注和页码尽量维持原位置；输出可选 **左右对照、交替页或仅译文**。
- **页面范围**：全部页或自定义范围（例如 `1-5,8`）；「不翻译参考文献」会从 References 起保留原文。
- **术语统一**：内置 AI / 大模型与交互设计两套预设术语库，也可导入自己的 CSV；支持翻译前自动提取术语。
- **兼容性选项**：跳过扫描件检测、OCR 兼容模式、兼容性优先（禁用富文本翻译）、自定义系统提示词、QPS 限速与参考文献起始页。
- **费用可见**：任务结束后显示输入 / 输出 token 和按可配置单价估算的费用，便于比较模型成本。
- **速度与用量**（v1.9.1）：
  - **关闭模型推理**（默认）：推理模型会先「想一遍」再翻译，同一段译文的输出 tokens 约为关闭后的 4 倍。
    DeepSeek / 智谱支持该开关，其他服务商自动忽略。
  - **同时翻译请求数**（默认 8）：每条请求都要等模型返回，调大并发比调大 QPS 更能缩短总时长。
  - **双语版式不额外花钱**：左右对照与仅译文的翻译过程完全一致，只多一次 PDF 落盘（实测 4 页：53.6 s vs 55.1 s）。
  - **术语自动提取按需开启**：它会给每页多发一轮模型请求（实测 4 页约 24 s、约 7k tokens），
    不需要术语表时会自动跳过。
- **译文完整性防护**（v1.8.1）：
  - 通过 `PYTHONPATH` 注入运行时防护，**不改动已安装的第三方 BabelDOC**：空译文自动按退避策略重试，仍为空则**拒绝应用空译文、保留原文**，也不写入翻译缓存。
  - 逐段记录 `EXTRACTED → QUEUED → TRANSLATING → TRANSLATED → RENDERED` 状态，失败标记为 `EMPTY / FAILED / RENDER_FAILED / KEPT_ORIGINAL`。
  - 每次任务结束后逐段核对源 PDF 与产物，并按版面覆盖率兜底检查整页空白；缺失时给出页号和段落 ID。
  - 结果卡片对大面积空白译页给出页号提示，可一键用兼容模式重译；「保留原文」计为未翻译，不会冒充成功。

> [!TIP]
> 初次翻译需要下载版面分析模型和字体，耗时与网速有关；之后会复用本机缓存。

### 桌面版的免费与本地模型

| 服务 | 需要 Key | 说明 |
| --- | :---: | --- |
| Google 翻译（免费） | 否 | 应用内置免费接口，不经过大模型；术语与公式保留一般，可能限流 |
| Google Gemini | 是 | AI Studio 提供免费额度；部分地区访问需要代理 |
| OpenRouter 免费模型 | 是 | 模型名以 `:free` 结尾即免费，通常限速或排队 |
| Ollama 本地 | 否 | 本机运行，完全免费；需先安装 Ollama 并拉取模型 |
| OpenAI / DeepSeek / GLM / Qwen / Kimi | 是 | 质量与术语统一最好，按服务商计费 |

> [!WARNING]
> Google 翻译使用非官方免费接口，稳定性和速度不受本项目控制；它不经过大模型，
> 复杂公式、占位符和长难句的效果不如 LLM。重要文档请使用付费模型或配合术语库。

### 阅读与批注

内置 PDF.js 阅读器，打开译文或双语 PDF 即可阅读和标注：

- **双语同步**：在左右对照 PDF 的任意一侧划词，另一侧对应段落会同步亮起；对应关系按版面位置估算，不保证逐词对齐。
- **八色高亮与六种样式**：荧光笔、蜡笔、手绘下划线、实线划掉、铅笔划掉、波浪线；手绘下划线可切轻微 / 自然 / 明显三档笔触；已有标记可原地改样式和颜色。
- **便签与页面文字**：便签可拖动；页面文字直接在页面上输入，拖动左上把手移动、右下把手缩放字号。
- **页边距批注**：批注可以显示在页面内，也可以排到页面右侧或左侧，并用圆角正交引线连回被批注的句子；左右分栏避免引线穿过正文。
- **颜色标签可管理**：颜色标签支持新增（可自选颜色）、删除和拖拽排序，自动保存；删除标签不会删除已有批注。划词后工具条末尾的「＋」可以直接挑一个颜色、创建标签并立即高亮。
- **撤销与重做**：高亮、便签、页面文字、画笔、删除、改色与批注文字修改都进入撤销栈，支持 `Ctrl+Z` / `Ctrl+Shift+Z`（macOS 为 `⌘Z`）。
- **纸面与水墨屏**：原色、暖纸、浅绿、雾蓝、浅粉、水墨屏等纸面；水墨屏只把页面转灰，批注颜色保持原样。
- **反色阅读**：一键把 PDF 页面切成深色背景、浅色文字，仅改变显示，不修改文件也不影响导出；开关状态会记住。
- **导出**：批注自动保存在当前工作区，可导出 Markdown，或导出带标准 PDF 注释的副本（`Ctrl+S`）。

<div align="center">
  <img src="docs/screenshots/reader-margin.png" width="92%" alt="页边距批注"/>
</div>

### 笔记与 AI 帮写

划词、AI 回答或手动新建都能存成笔记，笔记与论文互相跳转：

- **两种笔记**：手动新建默认是**独立笔记**；需要时再关联到原文的某页或某段选中文字，来源信息单独显示，可随时修改或解除关联。
- **悬浮窗口**：不挤占论文阅读区，左侧列表可收起进入专注编辑；窗口可拖动、八向拉伸、最小化与恢复，像 Word 一样用工具栏排版（标题、加粗、重点高亮、待办列表）。
- **自动保存与导出**：编辑实时保存，可导出 Markdown / HTML；结果库按来源文献与自定义分类整理，点击回到原文。
- **AI 帮写**：工具栏里的 ✦ AI 帮写支持润色、学术化、精简、扩展、整理结构、纠正语病，或按自定义要求改写选中内容 / 整篇笔记（范围可切换）。
- **先建议后写入**：结果以建议形式展示对比（建议 / 对比 / 原文），确认后才写入正文，并可一键撤销上次 AI 修改。
- **模型沿用 AI 助读配置**：不会在后台自动上传笔记；只有点击 AI 动作时才发送当前笔记文本。

<div align="center">
  <img src="docs/screenshots/reader-notes.png" width="92%" alt="悬浮笔记与来源关联"/>
</div>

<div align="center">
  <img src="docs/screenshots/reader-notes-ai.png" width="92%" alt="AI 帮写：先建议后写入"/>
</div>

### AI 助读与自动目录

阅读器右上角的「AI 助读」把「选中一句 → 提问 → 回到原文」串成一步：

- **引用提问**：在正文里选中一句，右键选「引用提问…」，选中的原文会作为引用卡片带进右侧面板；可以直接问「这个结论有实验支撑吗？」，也可以用推荐问题里的「解释这段」「它和上下文矛盾吗？」。
- **回答带出处**：回答中的每个论断后面都有 `p.N` 出处芯片，点一下回到对应页并闪烁高亮原文；回答末尾还有「依据」列表（页码 + 章节 + 原文片段）。片段由 ReadPI从 PDF 文本里检索补全，不是让模型自由编页码。
- **模型来源**：桌面版支持已登录的 Codex CLI、Kimi Code CLI、Claude Code 或兼容 OpenAI 的接口。公网访客需自行配置云端模型 API。
- **自动目录**：左侧新增「目录」页签。优先读 PDF 自带书签；没有书签时按字号、加粗、编号和常见章节名自动识别标题（含双栏论文的阅读顺序）。点击条目跳页并高亮标题，滚动时自动高亮当前章节，支持按标题过滤和「重新识别」。
- **隐私**：提问时只把检索到的相关原文片段（约 1 万字以内）发送给你选择的模型。共享版的 PDF、批注和会话记录保存在相应服务器工作区。

<div align="center">
  <img src="docs/screenshots/reader-ai.png" width="92%" alt="AI 助读：引用提问与出处"/>
</div>

<div align="center">
  <img src="docs/screenshots/reader-toc.png" width="92%" alt="自动识别目录"/>
</div>

### Zotero 集成

1. 从 ReadPI 首页的 Zotero 卡片下载插件，或下载 [babeldoc-zotero-1.4.0.xpi](https://github.com/PiDesign-314/ReadPI/raw/refs/heads/main/dist/babeldoc-zotero-1.4.0.xpi)。在 Zotero 7–10 打开「工具 → 插件 → 齿轮 → 从文件安装」。
2. **使用本机服务**时，保留空白的服务器地址和连接码。**连接公网共享版**时，在网页点击「连接当前工作区」，将完整 HTTPS 地址（含子路径）和生成的连接码填入「Zotero → 设置 → ReadPI」，点击「检测」。连接码可访问你的工作区，请勿分享，可在 ReadPI 设置中断开。
3. 在 Zotero 选中有 PDF 附件的文献，点击顶部 ReadPI 图标选择「阅读」或「翻译」。远程文库中标有「待在 Zotero 打开」的条目需要先在 Zotero 打开一次，插件才会上传该 PDF。

> [!IMPORTANT]
> 远程模式会同步文库快照，包括文件夹、文献字段、标签和部分条目笔记。打开或翻译时，插件把所选 PDF 的内容上传到服务器，不发送本机文件路径。译文和双语版默认会作为子附件回传，再由 Zotero 自己同步到云端。可以在插件设置中关闭自动回传。详见 [Zotero 配置与排查](docs/ZOTERO-INTEGRATION.md)。

<div align="center">
  <img src="docs/screenshots/zotero-library-light.png" width="88%" alt="结果库中的 Zotero 文库"/>
</div>

### 页面文字与字体

选中「页面文字」工具后点击页面即可就地输入，不再弹出独立编辑窗口：

- 底部文字格式条可改颜色、字号和字体。
- 字体浮层按「全部 / 我安装的 / 系统」分组（参考 Figma 的分类方式），支持搜索与预览。
- 可导入 `.ttf` / `.otf` / `.ttc` 字体，例如中文手写体；导入字体保存在运行 ReadPI 的设备上，不会进入仓库或安装包。
- 文字四周的虚线框可拖动和缩放；位置与字号按 PDF 坐标保存，刷新后保持。

### 术语库与结果库

- 术语库支持新建、编辑和导入 CSV；预设库可在设置里一键安装，按目标语言过滤。
- 结果库把同一篇论文的译文、双语 PDF 和术语表归入同一个子文件夹，支持搜索、排序、重命名、合集、回收站和打开文件所在位置。
- **拖拽归类**：把论文卡片拖到左侧合集即可归入该合集；拖到「未分类」可移出所有合集，也可以继续用卡片上的「归类」多选。
- **右键与版本**：Zotero 文献卡片支持「打开源文件所在位置」；结果卡片可定位到对应译文 PDF，并可切换原文 / 译文 / 双语版本。
- 在结果库中重命名论文时，子文件夹会一起改名，关联批注会跟随迁移。

<div align="center">
  <img src="docs/screenshots/library.png" width="88%" alt="结果库与合集"/>
</div>

### 设置与数据

工作区摘要支持直接编辑；完整设置收在「更多」弹窗里，翻译、模型、版式、术语库、Zotero 集成和高级选项都在一处：

<div align="center">
  <img src="docs/screenshots/settings.png" width="76%" alt="完整设置"/>
</div>

以下是 **Windows 桌面版** 的默认数据位置。共享版数据位于服务器的相应工作区。

| 内容 | 路径 |
| --- | --- |
| 设置（含 DPAPI 加密的 Key） | `%APPDATA%\BabelDOC-Studio\settings.json` |
| 术语库 | `%APPDATA%\BabelDOC-Studio\glossaries\*.csv` |
| 阅读批注 | `%APPDATA%\BabelDOC-Studio\annotations\<文档>.json` |
| 笔记与分类 | `%APPDATA%\BabelDOC-Studio\notes.json` |
| 拖拽上传的临时 PDF | `%APPDATA%\BabelDOC-Studio\uploads\` |
| Zotero 接入的 PDF 与关联记录 | `%APPDATA%\BabelDOC-Studio\zotero\` |
| 结果库附加目录与合集 | `%APPDATA%\BabelDOC-Studio\library.json` |
| 翻译账单 | `%APPDATA%\BabelDOC-Studio\billing.json` |
| 默认输出目录 | `%USERPROFILE%\Documents\BabelDOC-Studio` |

- Windows 桌面版使用 DPAPI 保护 API Key。其他平台的存储方式可能不同。
- 调用在线翻译或 AI 服务时，相关文本会发送给所选服务商。
- 导出带批注 PDF 时会写入标准注释，原 PDF 文件不会被修改。

## 常见问题

### 启动时提示「智能应用控制已阻止…」怎么办？

请先核对安装包来源和版本。如果 Windows 阻止运行，查看 [智能应用控制排查说明](docs/SMART-APP-CONTROL.md)，或使用上面的源码启动方式。

### 没有 API Key 可以用吗？

在桌面版可以。翻译设置里选择「Google 翻译（免费）」即可预览排版；也可以在本机安装 Ollama
并使用任意非空字符串作为 API Key。免费选项的质量和稳定性不如付费大模型。

### Google 翻译报错或一直排队？

Google 免费接口可能返回 429 限流，也可能因为网络无法访问。换用付费模型、降低 QPS，
或稍后重试；任务失败时日志里会保留具体原因。

### 译文出现大面积空白怎么办？

v1.8.1 起会在任务结束后检查产物：空译文会被拦截、重试或保留原文，结果卡片会给出空白页页号。
遇到长论文、复杂表格或富文本公式较多时，打开「更多 → 兼容性优先（禁用富文本翻译）」后重新翻译；
仍不完整时可在结果卡片上点「用兼容模式重译」。

### 批注提示「有批注没能保存」？

通常是应用窗口仍连着旧的后端进程（例如更新后没有重启）。阅读器顶部会出现「重启应用」提示条，
点一下会自动重启并刷新。仍失败时请检查 `%APPDATA%\BabelDOC-Studio` 是否可写。

### Zotero 里没有「在 ReadPI 中阅读」？

确认三件事：Zotero 版本是 7.0 及以上；「工具 → 插件」里的 **ReadPI** 已启用；
右键的是**有本地 PDF 附件**的文献（只有网址或还没下载附件的条目不会显示入口）。
插件可在「翻译设置 → Zotero 集成」里重新下载，安装说明和异常排查见
[docs/ZOTERO-INTEGRATION.md](docs/ZOTERO-INTEGRATION.md)。

### 笔记会不会被上传？

桌面版将 ReadPI 笔记保存在本机，共享版保存在服务器。使用 AI 帮写时，相关笔记内容会发给所选模型。连接远程 Zotero 时，文库快照也可能包含 Zotero 条目下的笔记摘要。

### 支持 macOS / Linux 吗？

当前发布包只提供 Windows 10/11 x64。源码理论上可以在其他桌面系统运行，但字体列表、
原生文件选择器和应用窗口目前主要针对 Windows。

### 会修改原始 PDF 吗？

不会。翻译结果是新文件；阅读批注保存在应用自己的数据目录，只有主动导出带批注 PDF 时才会另存副本。
Zotero 接入也只复制 PDF，不改动 Zotero 原件。

### 怎么更新或卸载？

新版本发布后，ReadPI 启动时会在顶栏提示「有新版本 vX.Y.Z」。点开提示可以查看更新说明，再选
「下载更新」把新包下载到「下载」文件夹（带 `.zip.sha256` 时自动校验 SHA-256），或点「打开下载页」
手动下载。拿到新包后关闭旧程序，解压**覆盖**原程序目录再启动即可；也可以解压到新目录再启动。

覆盖是安全的：设置、术语库、批注、笔记、译文和 Zotero 关联都保存在
`%APPDATA%\BabelDOC-Studio`（Zotero 接入的 PDF 在其 `zotero\` 子目录），与程序目录分开存放，
升级不会动这些数据。不想每次启动都检查，可以在「翻译设置」面板的「检查更新」区域关掉
「自动检查更新」，之后仍可随时手动点「检查更新」。

卸载时删除程序目录；如需清除个人数据，再手动删除 `%APPDATA%\BabelDOC-Studio` 和「文档」下的
`BabelDOC-Studio`。移动已翻译 PDF 的位置可能会改变批注关联，建议先导出带批注 PDF。

## 背景

上游 [BabelDOC](https://github.com/funstory-ai/BabelDOC) 专注于 PDF 解析、翻译与排版，主要提供
CLI / Python API；普通读者要完成一次舒服的论文翻译，还需要自己准备运行环境、模型 Key、术语表，
再找外部阅读器查看译文和做批注。

ReadPI 把这条链路整合进同一个工作区：

- 用本地 Flask 服务封装 BabelDOC，提供可视化任务、阶段进度、产物归档、完整性校验和费用统计；
- 内置 PDF.js 阅读器，把「翻译 → 对照阅读 → 高亮/便签/页边距批注 → 导出」放在同一个窗口；
- 把 AI 助读、自动目录、富文本笔记和 AI 帮写接进阅读流程，让「读不懂」到「记下来」不需要切换应用；
- 用 Zotero 插件把文献管理里的 PDF 直接带进来，复用已有译文、笔记和阅读进度；
- 用 Apple HIG 风格重做设置、结果库和阅读工具坞，减少命令行参数和配置文件的心智负担；
- 支持本机使用，也支持在自托管服务器上按工作区保存文献、笔记和账单。

## 路线图

- [x] Windows 免安装包（内置 Python / BabelDOC / 离线资源）
- [x] 内置 PDF 阅读器、八色高亮、六种标记样式与页边距批注
- [x] 页面文字就地编辑、字体分组与导入字体
- [x] 结果库、术语库预设、费用统计
- [x] 免费模型与 Google 免费翻译适配
- [x] AI 助读：引用提问、回答带 `p.N` 出处、点击回到原文
- [x] 自动识别目录（PDF 书签 / 字号启发式）与章节跳转
- [x] Zotero 集成：一键阅读 / 翻译、结果库 Zotero 文库、位置与成果复用
- [x] 富文本笔记、来源关联与 AI 帮写
- [x] 译文完整性校验、空译文拦截与兼容模式重译
- [ ] 扫描版 PDF 的完整 OCR 流程
- [ ] macOS / Linux 安装包与原生字体列表
- [ ] 同时启用多个术语库
- [ ] 更细粒度的逐段翻译进度
- [ ] 更多导出格式（全文 Markdown / DOCX）

## 已知限制

1. 进度是**阶段式**的（解析版面 → 提取术语 → 翻译正文 → 排版生成），不是逐段精确进度；完整性校验会补充逐段状态。
2. 多文件任务共用同一套页面范围、语言和模型设置。
3. Google 免费翻译是非官方接口，限流、失效和区域网络问题不受本项目管理。
4. 扫描版 PDF 的 OCR 兼容模式仍在完善，复杂扫描件可能需要先做 OCR；完整性校验对无文本层的页面只能做版面兜底判断。
5. 双语同步按版面位置估算，不是逐句对齐；交替页模式不做同步。
6. 阅读器按视口附近懒加载页面，刚滚动到新页时文字层可能有一小段补齐延迟。
7. 页面文字导出到 PDF 时使用兼容字体，可能与阅读器中选择的本地字体略有差异。
8. 目前只提供 Windows 字体列表；macOS / Linux 会回退到系统通用字库。
9. 桌面版 AI 助读默认调用本机已登录的 Codex / Kimi / Claude CLI；未安装或未登录时，需要在面板里改用 API Key，或先在终端完成对应 CLI 的登录。
10. 自动目录是启发式识别：没有样式、没有编号的标题可能漏掉，且最多扫描前 80 页；可以点「重新识别」重试，或在有 PDF 书签的文件上使用。
11. 回答里的页码由模型按给定材料标注，再由 ReadPI 校验并补全引用片段；极少数压缩或特殊排版的 PDF 可能定位不到原文，此时会跳到对应页而不是高亮具体行。
12. 免安装包目前**未做代码签名**，Windows 11 智能应用控制（SAC）开启时会被拦截；处理办法见 [解压与「智能应用控制」](#解压与智能应用控制) 和 [docs/SMART-APP-CONTROL.md](docs/SMART-APP-CONTROL.md)。
13. Zotero 文库快照只读。译文回传需要原文献关联，批注同步仅适用于已回传的译文附件。

## 开发

### 项目结构

<details>
<summary>展开目录说明</summary>

```text
app.py                  Flask 服务 + API + 启动器
core/
  config.py             设置持久化（API Key 走 DPAPI 加密）
  providers.py          服务商预设
  runner.py             调用 BabelDOC、流式日志、阶段进度、产物重命名
  babelguard/           运行时防护：空译文重试、逐段状态与缓存保护
  translate_qa.py       译文完整性校验：逐段核对与版面覆盖率兜底
  library.py            结果库：扫描 / 分组 / 合集 / 重命名 / 回收站 / 缩略图
  annotations.py        阅读批注的本地存储
  notes.py              富文本笔记、分类与来源关联
  ai_reader.py          AI 助读：检索、prompt、CLI / API 适配、引文解析
  toc.py                目录：PDF 书签读取与启发式标题识别
  fonts.py              本机 / 导入字体注册与字体文件服务
  pdfexport.py          把批注写成标准 PDF 注释，并从 PDF 读回
  batches.py            串行批量任务队列
  billing.py            工作区翻译账单
  zotero_pairing.py     远程配对与一次性登录票据
  zotero_marks.py       译文批注同步
  zotero.py             Zotero 插件接口、附件接入与位置映射
  zotero_library.py     Zotero 文库只读快照
  presets.py            预设术语库的安装与去重
presets/                内置术语库 CSV（AI / 大模型、交互设计）
web/
  index.html            翻译界面（入口 + 工作区）
  library.html          结果库
  viewer.html           内置 PDF 阅读器 + 批注
  app.js               工作区交互
  viewer.js            阅读器与批注逻辑
  notes.js             悬浮富文本笔记 + AI 帮写
  reader-toc.js        阅读器目录面板
  reader-ai.js         阅读器 AI 助读面板
  reverse-reading.js   反色阅读
  hand-underline.js    手绘下划线渲染
  styles.css / viewer.css / notes.css / reader-ai.css
  pdfjs/                PDF.js 本地副本
tests/                  离线测试与阅读器 UI 冒烟
tools/                  图标、便携包构建、Zotero 插件、签名与快捷方式
docs/screenshots/       文档截图
```

</details>

### 测试与构建

```powershell
# 单元测试
python -m pytest -q

# 阅读器 UI 冒烟（Playwright + Edge）
python tests/reader_ui_smoke.py

# 划词选区绘制回归（连续色带 / 无叠色 / 预览与高亮一致）
python tests/selection_paint_ui.py

# 标记样式 / 颜色标签 / 页边距引线 / 反色阅读（Playwright + Edge）
python tests/style_tools_ui.py
python tests/color_tags_ui.py
python tests/leader_lines_ui.py
python tests/reverse_reading_ui.py

# AI 助读 + 自动目录 / 笔记与 AI 帮写（Playwright + Edge）
python tests/reader_ai_toc_ui.py
python tests/notes_ui_smoke.py

# Zotero 接入与插件
python tests/test_zotero.py
python tests/test_zotero_prepare.py

# 构建 Windows 免安装包（未签名）
python tools/build_portable.py

# 构建 Zotero 插件
python tools/build_zotero_plugin.py

# 审计包内 exe / dll / pyd 的签名状态
powershell -NoProfile -ExecutionPolicy Bypass -File tools/sign_release.ps1 `
  -Path dist/BabelDOC-Studio-Windows-x64 -Mode Audit

# 带代码签名构建（需要证书，先看 docs/SMART-APP-CONTROL.md）
$env:SIGN_CERT_THUMBPRINT = '<证书指纹>'
python tools/build_portable.py --sign
```

> [!NOTE]
> 构建产物在 `dist/BabelDOC-Studio-Windows-x64.zip`，并生成对应的 SHA-256 校验文件；
> 打包脚本不会复制个人设置、密钥或论文。构建会用 Windows 自带的 .NET Framework `csc.exe`
> 编译 `BabelDOC Studio.exe` 启动器（找不到时退化为 `Start.bat`）。未签名的包在开启 Windows 11
> 智能应用控制的机器上会被拦截，发版前请按 [docs/SMART-APP-CONTROL.md](docs/SMART-APP-CONTROL.md) 检查签名状态。

## 参与贡献

欢迎提交 Bug、可复现的 PDF、文档修正和兼容性改进。涉及解析、渲染、翻译服务集成或大范围 UI
改动的 PR，建议先开 Issue 讨论，避免与当前路线冲突。

提交前请至少运行：

```powershell
python -m pytest -q
python tests/reader_ui_smoke.py
python tests/selection_paint_ui.py
```

请不要把 `dist/`、`papers/`、`.tmp/`、个人 API Key 或论文 PDF 提交到仓库。

## 致谢

- [BabelDOC](https://github.com/funstory-ai/BabelDOC)：PDF 解析、翻译与排版核心
- [PDF.js](https://mozilla.github.io/pdf.js/)：内置阅读器
- [Flask](https://flask.palletsprojects.com/)、[PyMuPDF](https://pymupdf.readthedocs.io/)：本地服务与 PDF 处理
- [Zotero](https://www.zotero.org/)：文献管理与插件宿主
- 所有 OpenAI 兼容模型服务商，以及提供免费额度的 Google AI Studio / OpenRouter / Ollama
- 术语预设参考了公开的机器学习与 HCI 术语资料，详见 `presets/`
- 文档演示截图使用公开论文 *Attention Is All You Need*（arXiv:1706.03762），版权归原作者所有

## Star History

<a href="https://star-history.com/#PiDesign-314/ReadPI&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=PiDesign-314/ReadPI&type=Date&theme=dark" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=PiDesign-314/ReadPI&type=Date" />
    <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=PiDesign-314/ReadPI&type=Date" />
  </picture>
</a>

---

各版本更新内容见 [CHANGELOG.md](CHANGELOG.md)。

> 仓库原名 `Pi_BabelDOC-Studio`，现更名为 `ReadPI` 与工具名保持一致；旧链接和旧 Release 地址会自动跳转。
