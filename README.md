<p align="center">
  <a href="https://plotpilot.xyz/"><img src="frontend/src/assets/brand-logo.png" width="158" alt="PlotPilot · 墨枢"></a>
</p>

---

<p align="center">
  <strong>简体中文</strong> |
  <a href="README.en.md">English</a> |
  <a href="https://plotpilot.xyz/">官网</a> |
  <a href="docs/README.md">文档</a> |
  <a href="#源码启动">开发</a> |
  <a href="https://github.com/shenminglinyi/PlotPilot/issues">反馈</a>
</p>

<p align="center">
  <a href="requirements.txt"><img src="https://img.shields.io/badge/Python-3.14-3876ac?logo=python&amp;logoColor=white" alt="Python"></a>
  <a href="interfaces/main.py"><img src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&amp;logoColor=white" alt="FastAPI"></a>
  <a href="frontend/package.json"><img src="https://img.shields.io/badge/Vue-3-42b883?logo=vuedotjs&amp;logoColor=white" alt="Vue"></a>
  <a href="frontend/tsconfig.json"><img src="https://img.shields.io/badge/TypeScript-3178c6?logo=typescript&amp;logoColor=white" alt="TypeScript"></a>
  <a href="frontend/src-tauri/"><img src="https://img.shields.io/badge/Tauri-24a9bf?logo=tauri&amp;logoColor=white" alt="Tauri"></a>
</p>

<p align="center">
  <a href="https://github.com/shenminglinyi/PlotPilot/releases/latest"><img src="https://img.shields.io/github/v/release/shenminglinyi/PlotPilot?logo=github&amp;color=2563eb" alt="Release"></a>
  <a href="https://github.com/shenminglinyi/PlotPilot/releases"><img src="https://img.shields.io/github/downloads/shenminglinyi/PlotPilot/total?color=0d9488" alt="Downloads"></a>
  <a href="https://github.com/shenminglinyi/PlotPilot/stargazers"><img src="https://img.shields.io/github/stars/shenminglinyi/PlotPilot?style=flat&amp;logo=github&amp;color=d4932e" alt="Stars"></a>
  <a href="https://github.com/shenminglinyi/PlotPilot/graphs/contributors"><img src="https://img.shields.io/github/contributors/shenminglinyi/PlotPilot?color=6366f1" alt="Contributors"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache_2.0_%2B_Commons_Clause-54657e" alt="Apache 2.0 + Commons Clause"></a>
</p>

<p align="center">
  <a href="https://github.com/shenminglinyi/PlotPilot/releases/download/v4.13.0/PlotPilot_4.13.0_x64-setup.exe"><img src="docs/assets/download-windows.svg" width="222" alt="下载 PlotPilot 4.13.0 · Windows x64 (EXE)"></a>
  <a href="https://github.com/shenminglinyi/PlotPilot/releases/download/v4.13.0/PlotPilot_4.13.0_aarch64.dmg"><img src="docs/assets/download-mac-arm.svg" width="222" alt="下载 PlotPilot 4.13.0 · macOS Apple Silicon (DMG)"></a>
  <a href="https://github.com/shenminglinyi/PlotPilot/releases/download/v4.13.0/PlotPilot_4.13.0_x64.dmg"><img src="docs/assets/download-mac-intel.svg" width="222" alt="下载 PlotPilot 4.13.0 · macOS Intel (DMG)"></a>
</p>

# PlotPilot · 墨枢

**写长篇小说，也能走进书里做主角。** PlotPilot 是一款在本地运行的 AI 小说创作工具，提供 Windows、macOS 桌面应用和 Web 版。你可以在同一个工作台里规划卷章、写正文、查人物关系和追踪伏笔。

如果拿不准一个转折，就从原文进入「入戏」。试着把同一封信交给两个不同的人，看看谁会替你保守秘密，再把满意的段落带回编辑器。

**[下载最新版](https://github.com/shenminglinyi/PlotPilot/releases/latest) · [快速开始](#快速开始) · [入戏指南](docs/PLAY.md) · [从源码运行](#源码启动)**

[桌面版 v4.13.0](https://github.com/shenminglinyi/PlotPilot/releases/tag/v4.13.0) 已加入「入戏」。上方三个按钮可直接下载此版本。

## 界面预览

[![PlotPilot 桌面 App 与黑金主题书架](docs/assets/desktop-overview.png)](docs/screenshots/library.png)

[桌面启动页](docs/screenshots/desktop.png) · [作品书架](docs/screenshots/library.png) · [伏笔账本](docs/screenshots/workbench-foreshadowing.png) · [知识图谱](docs/screenshots/workbench-knowledge.png) · [入戏](docs/screenshots/play-story.png) · [故事手机](docs/screenshots/play-avatar.png)

## 快速开始

### 安装桌面 App

打开 [GitHub Releases](https://github.com/shenminglinyi/PlotPilot/releases/latest)，在 **Assets** 中按系统选择安装包。[桌面 App](docs/screenshots/desktop.png) 内置本地服务，无需另装 Python 或 Node.js。

| 平台 | 安装包文件名结尾 |
| --- | --- |
| Windows 64 位 | `_x64-setup.exe` |
| Mac · Apple 芯片 | `_aarch64.dmg` |
| Mac · Intel 芯片 | `_x64.dmg` |

### 连接模型

从书架打开 **AI 控制台**，也可以在工作台选择 **AI 工具 → AI 控制台**。选择服务商，填写接入地址和 API Key，从列表选取或手动填写模型 ID。支持 OpenAI 兼容接口、Anthropic、Gemini 和火山方舟等。

先点 **测试连接**，再保存配置。使用备用档案时点 **保存并启用**，在「当前模型」中确认。测试连接本身不会切换模型。

### 写第一章

1. 在[作品书架](docs/screenshots/library.png)点 **创建第一部作品** 或 **新建作品**，填入书名、梗概和目标篇幅。
2. 跟随新书向导整理世界观、角色和大纲。先读一遍人物的目标与限制，再决定第一章要发生什么。
3. 进入工作台，选择 **辅助撰稿** 自己写或生成一章。确认方向后，再用 **托管撰稿** 设置推进范围和审阅方式。

> 截图采用黑金主题。打开 **应用设置 → 外观与显示 → 配色主题**，选择 **黑金**。

## 长篇写作

**写到第十六章，还能查到第五章留下的威胁。** 在《无敌》的工作台里，左侧目录按幕组织章节，中央是正文和检查结果，右侧的伏笔账本保留每条伏笔的来源章节。

[![《无敌》第十六章「父子对峙」的正文、章节检查和伏笔账本](docs/screenshots/workbench-foreshadowing.png)](docs/screenshots/workbench-foreshadowing.png)

| 写作时的问题 | 工作台里的做法 |
| --- | --- |
| 两个人上次见面是什么关系？ | 打开 **作品基础 → 知识库**，按人物或关系检索全书事实，沿着[知识图谱](docs/screenshots/workbench-knowledge.png)检查相关事件。 |
| 这章该收哪条线？ | 打开 **写作支撑 → 伏笔**，筛选「本章到期」，回看埋设位置，再决定如何兑现。 |
| 这一章写完还缺什么？ | 在 **章节工具 → 检查结果** 查阅正文结构、张力评估和章后处理进度。 |
| 想复用自己的审稿规则？ | 在 **社区工坊 → 样书试用** 调整规则，保存到「我的工具」。[用样书做一个写作工具](docs/PROMPT_WORKSHOP.md) |

<details>
<summary><strong>查看同一章的知识图谱与全书检索</strong></summary>

[![切换到作品基础，在正文旁查看人物、地点与事件的关系](docs/screenshots/workbench-knowledge.png)](docs/screenshots/workbench-knowledge.png)

</details>

定稿后，可将作品导出为 EPUB、DOCX、PDF 或 Markdown。

## 入戏

> 车票上的名字正在消失。广播下一次点名时，你会替她念出来吗？

[![《下一站，你的名字》第六回，三名乘客、正在变化的车票、本幕目标与成就](docs/screenshots/play-story.png)](docs/screenshots/play-story.png)

**不配模型也能玩。** 打开 **入戏 → 进入雾港**，在《雾港来信》中接听电台、拆开信件、点亮引航灯。三次行动，六种结局。想自由演绎，再到 AI 控制台连接文本模型。

**从一句话开局。** 在「入戏」里点「设定主角」，[选一张头像](docs/screenshots/play-avatar.png)，写下主角的身份、性格和经历。把下面这段放进「故事开场」，就可以用自己的行动接着演。

> 一列绿皮火车已经开了三天，窗外始终是同一座站台。广播刚念到我的名字，对面的乘客就把车票翻了过去。

**从自己的小说开局。** 在工作台点「从作品入戏」，选择已保存的章节和起点。在「剧情图」回到分岔处，换一个决定，比较两条路线里的人物反应。走到结局后，还可以沿这条路线续演下一幕。

[![故事手机的头像选择界面，支持都市、日常、古风、奇幻和科幻图库](docs/assets/story-phone.png)](docs/screenshots/play-avatar.png)

- **角色有各自的打算。** 新遇到的人会进入人物关系和通讯录。角色可能主动发来消息、请求帮助或送来道具，也可能拒收你的礼物。
- **手机里的事会回到主线。** 私聊不占行动次数，交流和赠礼会影响信任。点「跟进主线」把线索带入行动框，改好后再行动。
- **每条路线都有自己的记录。** 角色面板可查看主角属性与关系变化，任务和成就记录这一路做过的事。不同分支可以分别回看。

**原稿由你决定。** 作品入戏时，先「摘录」喜欢的段落，再选「送回本章」。编辑器会预览插入位置，只有点击「确认插入并保存」才会改动原文。[查看玩法、分支与存档规则 →](docs/PLAY.md)

## 源码启动

准备 Git、Python 3.14 和 Node.js 22.12+（推荐 22 或 24 的 LTS 版）。先克隆仓库并构建前端，再为当前系统启动本地服务。FastAPI 同时提供页面和 API。

```sh
git clone https://github.com/shenminglinyi/PlotPilot.git
cd PlotPilot
npm --prefix frontend ci
npm --prefix frontend run build
```

**Windows · PowerShell**

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn interfaces.main:app --host 127.0.0.1 --port 8005
```

**macOS / Linux**

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn interfaces.main:app --host 127.0.0.1 --port 8005
```

启动后打开 [作品书架](http://127.0.0.1:8005/) · [入戏](http://127.0.0.1:8005/play) · [雾港来信](http://127.0.0.1:8005/play/harbor) · [API 文档](http://127.0.0.1:8005/docs)。

<details>
<summary><strong>开发模式与常见启动问题</strong></summary>

- **要改前端**　保留 8005 端口的后端，在另一终端运行 `npm --prefix frontend run dev`，打开 [Vite 开发页](http://127.0.0.1:3005/)。开发页的 `/api` 请求默认转发到 8005。
- **端口被占用**　使用构建后的页面时，可把启动命令的 `--port 8005` 改成空闲端口，访问地址同步修改。开发模式还需调整 [Vite 代理](frontend/vite.config.ts)。
- **只看到 API 或页面仍是旧版**　确认 `frontend/dist/index.html` 存在，重新构建前端后重启后端。
- **仅调试界面**　可在启动前设置 `DISABLE_AUTO_DAEMON=1`，停用自动启动的写作守护进程。使用托管撰稿前取消该变量并重启。

</details>

## 数据与模型

| 内容 | 保存与使用方式 |
| --- | --- |
| 小说、设定和游玩存档 | 默认保存在本地 SQLite。源码版使用仓库下的 `data/`，桌面 App 使用系统应用数据目录。迁移前先退出应用，备份整个数据目录。 |
| AI 写作与自由演绎 | 调用你选择的模型服务，发送任务所需的正文、设定或对话。以章节入戏时，开场原文截到选中句末，含该句在内最多 4,000 个字符。提供商可能按用量计费。 |
| 头像 | 主角的图库选择随存档保存。自行上传的图片只保存在当前浏览器或桌面应用的本地存储中。 |
| 社区工坊 | 样书试用离线运行。浏览在线资源会向所选社区服务发送目录查询和搜索词。登录后使用随机安装标识，打开社区详情时记录浏览。收藏和评论由用户主动提交。工坊不上传本地手稿。 |
| 社区登录 | 短期访问令牌只在内存中。刷新凭据由 Windows 凭据管理器、macOS 钥匙串或 Linux Secret Service 保管。无法使用时只保留当前进程会话。升级旧版或切换社区地址后需重新登录。[配置与迁移说明](docs/COMMUNITY_PRIVACY.md) |

模型也可通过 [环境变量示例](.env.example) 配置。使用本地向量模型前，参阅 [嵌入模型指南](docs/embedding_model_download_guide.md) 和 [可选依赖](requirements-local.txt)。

## 开发与贡献

工作台使用 Vue 3 和 TypeScript，桌面端使用 Tauri。后端通过 FastAPI 提供接口，章节写作和「入戏」各自管理进度与存档。

| 想改哪部分 | 从哪里读起 |
| --- | --- |
| 章节生成与审阅 | [运行入口](engine/runtime/engine_daemon.py) · [章节管线](engine/pipeline/) · [架构说明](docs/ARCHITECTURE.md) |
| 人物、分支与互动规则 | [领域规则](domain/play/) · [演绎服务](application/play/) · [前端界面](frontend/src/features/play/) |
| 提示词与示例插件 | [提示词包](infrastructure/ai/prompt_packages/README.md) · [工坊贡献指南](docs/PROMPT_WORKSHOP.md) |
| 桌面打包与发布 | [本地构建](docs/BUILD_INSTALLER.md) · [发布流程](docs/RELEASE_DESKTOP.md) |

在仓库根目录激活虚拟环境后，按改动范围运行检查。Windows 用 `.\.venv\Scripts\Activate.ps1`，macOS 和 Linux 用 `source .venv/bin/activate`。

```sh
python scripts/check_docs.py
python -m pytest tests/unit -q --tb=short
npm --prefix frontend run build
```

欢迎[报告问题](https://github.com/shenminglinyi/PlotPilot/issues/new)或提交 Pull Request。请说明复现步骤、改动范围和验证结果，界面改动附截图。提交前移除密钥、私人稿件、数据库、日志和构建产物。

[文档索引](docs/README.md) · [贡献者](CONTRIBUTORS.md) · [维护者联系（抖音 91472902104）](https://www.douyin.com/user/MS4wLjABAAAA91472902104)

## 许可证

PlotPilot 采用 **Apache License 2.0 + Commons Clause v1.0**。授权不包含附加条款所定义的「销售」权利。具体定义和署名要求见 [LICENSE](LICENSE)。
