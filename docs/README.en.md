# PlotPilot documentation

[简体中文](README.md) · **English** · [Project overview](../README.en.md)

Start with the [desktop app](../README.en.md#quick-start) or [run the web app from source](../README.en.md#run-from-source). See [data and models](../README.en.md#data-and-models) for local storage, backups and model requests.

| Guide | What it covers | Language |
| --- | --- | --- |
| [Story Mode](PLAY.en.md) | Create a character, send messages, exchange items, explore branches and return excerpts to a draft | English · [中文](PLAY.md) |
| [Architecture](ARCHITECTURE.md) | Layers, module boundaries and data flow | Chinese |
| [Prompt workshop](PROMPT_WORKSHOP.md) | Try a prompt on a sample, build a personal writing tool and contribute plugins | Chinese |
| [Desktop builds](BUILD_INSTALLER.md) | Build packages for Windows and macOS locally | Chinese |
| [Desktop releases](RELEASE_DESKTOP.md) | Signing, GitHub Actions and release verification | Chinese |
| [Logging](LOGGING.md) | Configure logs and troubleshoot failures | Chinese |
| [Embedding models](embedding_model_download_guide.md) | Download and configure a local embedding model | Chinese |

For configuration examples, see [`.env.example`](../.env.example). After editing or moving documentation, run `python scripts/check_docs.py` at the repository root. Keep private manuscripts, customer data, logs with secrets and temporary review files out of the repository.
