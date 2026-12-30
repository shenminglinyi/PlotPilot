<p align="center">
  <a href="https://plotpilot.xyz/"><img src="frontend/src/assets/brand-logo.png" width="158" alt="PlotPilot · 墨枢"></a>
</p>

---

<p align="center">
  <a href="README.md">简体中文</a> |
  <strong>English</strong> |
  <a href="https://plotpilot.xyz/">Site</a> |
  <a href="docs/README.en.md">Docs</a> |
  <a href="#run-from-source">Develop</a> |
  <a href="https://github.com/shenminglinyi/PlotPilot/issues">Issues</a>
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
  <a href="https://github.com/shenminglinyi/PlotPilot/releases/download/v4.13.0/PlotPilot_4.13.0_x64-setup.exe"><img src="docs/assets/download-windows.svg" width="222" alt="Download PlotPilot 4.13.0 · Windows x64 (EXE)"></a>
  <a href="https://github.com/shenminglinyi/PlotPilot/releases/download/v4.13.0/PlotPilot_4.13.0_aarch64.dmg"><img src="docs/assets/download-mac-arm.svg" width="222" alt="Download PlotPilot 4.13.0 · macOS Apple Silicon (DMG)"></a>
  <a href="https://github.com/shenminglinyi/PlotPilot/releases/download/v4.13.0/PlotPilot_4.13.0_x64.dmg"><img src="docs/assets/download-mac-intel.svg" width="222" alt="Download PlotPilot 4.13.0 · macOS Intel (DMG)"></a>
</p>

# PlotPilot · 墨枢

**Write a novel. Step into the scene.** PlotPilot is an AI writing app for long fiction. It runs locally on Windows and macOS, or in a browser with the local server. Plan chapters, draft scenes, look up character relationships and track loose ends alongside your manuscript.

Stuck on a turning point? In **Story Mode (入戏)**, play the scene twice. Hand the same letter to two different people and see who keeps your secret. Bring the passage you like back into your draft.

**[Download the latest release](https://github.com/shenminglinyi/PlotPilot/releases/latest) · [Quick start](#quick-start) · [Story Mode guide](docs/PLAY.en.md) · [Run from source](#run-from-source)**

[Desktop v4.13.0](https://github.com/shenminglinyi/PlotPilot/releases/tag/v4.13.0) includes Story Mode. The three buttons above download this version directly.

## Screenshots

[![PlotPilot desktop app and the bookshelf in the Black & Gold theme](docs/assets/desktop-overview.png)](docs/screenshots/library.png)

[Launch screen](docs/screenshots/desktop.png) · [Bookshelf](docs/screenshots/library.png) · [Foreshadowing](docs/screenshots/workbench-foreshadowing.png) · [Knowledge graph](docs/screenshots/workbench-knowledge.png) · [Story Mode](docs/screenshots/play-story.png) · [Story phone](docs/screenshots/play-avatar.png)

## Quick start

### Install the desktop app

Choose an installer under **Assets** on [GitHub Releases](https://github.com/shenminglinyi/PlotPilot/releases/latest). The [desktop app](docs/screenshots/desktop.png) includes its own local server. You can skip installing Python and Node.js.

| Platform | Filename ending |
| --- | --- |
| Windows x64 | `_x64-setup.exe` |
| Mac with Apple silicon | `_aarch64.dmg` |
| Mac with an Intel processor | `_x64.dmg` |

### Connect a model

The interface shown here is in Chinese. Look for **AI 控制台** on the bookshelf or **AI 工具 → AI 控制台** in the editor. Choose a provider, enter the endpoint and API key, then select a model ID or type one in. Options include OpenAI-compatible APIs, Anthropic, Gemini and Volcengine Ark.

Select **测试连接** to test the connection, then save. To switch to another profile, choose **保存并启用** and check **当前模型**. Testing a connection leaves the active model unchanged.

### Write your first chapter

1. On the [bookshelf](docs/screenshots/library.png), select **创建第一部作品** or **新建作品**. Enter a title, a synopsis and a target length.
2. Follow the setup wizard to sketch the world, cast and outline. Review what each character wants and what stands in their way.
3. Open **辅助撰稿** to write or generate a chapter. Once the draft is headed in the right direction, use **托管撰稿** to set how far to continue and when to pause for review.

> To match the screenshots, select **应用设置 → 外观与显示 → 配色主题 → 黑金** (Black & Gold).

## Writing a novel

**A threat made in Chapter 5 still matters in Chapter 16.** In the screenshot, the chapter tree sits on the left, the draft and review tools occupy the center, and the ledger on the right links each unresolved thread to the chapter that introduced it.

[![Chapter 16, Father and Son, with structural checks and the foreshadowing ledger](docs/screenshots/workbench-foreshadowing.png)](docs/screenshots/workbench-foreshadowing.png)

| Question | Where to look |
| --- | --- |
| Where did these two characters leave things? | Search **作品基础 → 知识库** for names or relationships. Follow the [knowledge graph](docs/screenshots/workbench-knowledge.png) to related events. |
| Which thread needs a payoff? | Open **写作支撑 → 伏笔** and filter by **本章到期**. Reread the setup before deciding how to resolve it. |
| What needs attention in this draft? | Check **章节工具 → 检查结果** for structure, tension and post-chapter processing. |
| Can I reuse my own review rules? | Try them on a sample in **社区工坊 → 样书试用**, then save them to **我的工具**. [Workshop guide in Chinese](docs/PROMPT_WORKSHOP.md) |

<details>
<summary><strong>See the same chapter with search and the knowledge graph open</strong></summary>

[![Relationships between people, places and events beside the manuscript](docs/screenshots/workbench-knowledge.png)](docs/screenshots/workbench-knowledge.png)

</details>

Export your finished manuscript as EPUB, DOCX, PDF or Markdown.

## Story Mode

> The name on her ticket is fading. When the conductor calls again, will you say it out loud for her?

[![Next Stop, Your Name, turn six. Three passengers, a changing ticket, objectives and achievements](docs/screenshots/play-story.png)](docs/screenshots/play-story.png)

**Try a story without a model.** Open **入戏 → 进入雾港** to play *Letters from Fog Harbor*. Listen to the radio, open a letter and light a beacon. You have three actions and six possible endings. Connect a text model for free-form play.

**Start with a sentence.** Open **设定主角** to [choose a portrait](docs/screenshots/play-avatar.png), then give your character a role, a personality and a past. Paste this into **故事开场** and decide what to do next.

> The train has been running for three days, but the same platform is still outside the window. The moment the loudspeaker calls my name, the passenger opposite me turns her ticket face down.

**Start from your novel.** Select **从作品入戏** in the editor, choose a saved chapter and pick a starting point. Use the story map (**剧情图**) to return to a fork, make a different choice and compare the two outcomes. You can continue a completed route into another act.

[![The story phone with portrait options for contemporary, everyday, historical, fantasy and science fiction settings](docs/assets/story-phone.en.png)](docs/screenshots/play-avatar.png)

- **Characters have their own motives.** People you meet appear in your contacts. They can message you first, ask for help, send an item or turn down a gift.
- **Messages can change the story.** Private chats cost no turns. Messages and gifts can change trust. Select **跟进主线** to bring a suggestion into the action box and edit it before you act.
- **Each route has a history.** Check your profile and relationships, track objectives and see which achievements you earned along the way.

**You control the manuscript.** When playing from a chapter, select **摘录** to save a passage and **送回本章** to preview where it would go. Only **确认插入并保存** inserts it and saves the chapter. [Read about branches, saves and excerpts →](docs/PLAY.en.md)

## Run from source

Install Git, Python 3.14 and Node.js 22.12+ (22 or 24 LTS recommended). Clone the repository and build the frontend, then follow the instructions for your operating system. FastAPI serves both the app and the API.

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

Once the server starts, open the [bookshelf](http://127.0.0.1:8005/), [Story Mode](http://127.0.0.1:8005/play), [Letters from Fog Harbor](http://127.0.0.1:8005/play/harbor) or the [API docs](http://127.0.0.1:8005/docs).

<details>
<summary><strong>Development mode and troubleshooting</strong></summary>

- **Frontend changes.** Keep the backend running on port 8005. In another terminal run `npm --prefix frontend run dev` and open [Vite](http://127.0.0.1:3005/). The dev server proxies `/api` to port 8005 by default.
- **Port in use.** Change `--port 8005` to an available port and update the URL. In development, also update the [Vite proxy](frontend/vite.config.ts).
- **Missing or outdated UI.** Check for `frontend/dist/index.html`, rebuild the frontend and restart the backend.
- **UI-only development.** Set `DISABLE_AUTO_DAEMON=1` before starting the server to keep the writing daemon off. Unset it and restart before using managed drafting.

</details>

## Data and models

| Data or feature | Where it goes |
| --- | --- |
| Manuscripts, notes and saved stories | Stored in local SQLite by default. Source builds use `data/` in the repository. Desktop builds use the system app data directory. Quit the app and back up the whole directory before migrating. |
| AI writing and free-form play | Your chosen provider receives the text, setting or dialogue needed for a request. When you start from a chapter, the opening excerpt ends with the selected sentence and includes up to 4,000 characters. Usage fees may apply. |
| Portraits | A library selection travels with the save. Uploaded images stay in the current browser or desktop app's local storage. |
| Community workshop | Samples work offline. Browsing the online catalog sends queries and search terms to the selected service. Signed-in use sends a random installation ID and records views of community items. You choose when to save an item or submit a comment. The workshop never uploads local manuscripts. |
| Community sign-in | Access tokens stay in memory. Windows Credential Manager, macOS Keychain or Linux Secret Service stores the refresh credential. Without a supported system vault, sign-in lasts only for this process. Sign in again after upgrading a legacy session or switching servers. |

You can also configure models with [environment variables](.env.example). For local embeddings, see the [model setup guide](docs/embedding_model_download_guide.md) and [optional dependencies](requirements-local.txt).

## Development and contributions

The editor uses Vue 3 and TypeScript. Tauri packages the desktop app and FastAPI serves the backend. Chapter drafting and Story Mode track progress separately.

| Area | Start here |
| --- | --- |
| Drafting and review | [Runtime](engine/runtime/engine_daemon.py) · [Chapter pipeline](engine/pipeline/) · [Architecture](docs/ARCHITECTURE.md) |
| Characters and branches | [Domain rules](domain/play/) · [Application services](application/play/) · [UI](frontend/src/features/play/) |
| Prompts and sample plugins | [Prompt packages](infrastructure/ai/prompt_packages/README.md) · [Workshop guide](docs/PROMPT_WORKSHOP.md) |
| Desktop distribution | [Local builds](docs/BUILD_INSTALLER.md) · [Releases](docs/RELEASE_DESKTOP.md) |

Activate the virtual environment at the repository root with `.\.venv\Scripts\Activate.ps1` on Windows or `source .venv/bin/activate` on macOS and Linux. Run the checks relevant to your changes.

```sh
python scripts/check_docs.py
python -m pytest tests/unit -q --tb=short
npm --prefix frontend run build
```

[Open an issue](https://github.com/shenminglinyi/PlotPilot/issues/new) or send a pull request. Include steps to reproduce the problem, the scope of your changes and how you tested them. Add screenshots for UI changes. Keep secrets, private manuscripts, databases, logs and build outputs out of commits.

[Documentation](docs/README.en.md) · [Contributors](CONTRIBUTORS.md) · [Maintainer on Douyin](https://www.douyin.com/user/MS4wLjABAAAA91472902104)

## License

PlotPilot uses **Apache License 2.0 with Commons Clause v1.0**. The grant excludes the right to “Sell” as defined in the additional terms. See [LICENSE](LICENSE) for the definition and attribution requirements.
