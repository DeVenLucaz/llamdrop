# llamdrop 🦙

> **Run AI on any device. No PC. No subscription. No struggle.**

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Android%20%7C%20Linux%20%7C%20RPi-green.svg)]()
[![Code Check](https://github.com/DeVenLucaz/llamdrop/actions/workflows/code-check.yml/badge.svg)](https://github.com/DeVenLucaz/llamdrop/actions/workflows/code-check.yml)
[![Free Forever](https://img.shields.io/badge/Free-Forever-brightgreen.svg)]()
[![Version](https://img.shields.io/badge/Version-0.10.5-blue.svg)](https://github.com/DeVenLucaz/llamdrop/releases/latest)

---

## What is llamdrop?

llamdrop is a **free, open-source** tool that lets anyone run a local AI model on whatever device they own — an Android phone, an old laptop, a Raspberry Pi, a budget PC, even an embedded Linux board.

It **reads your hardware automatically**, detects your exact chip, RAM, swap/zram, GPU, and platform, then filters for AI models that fit your specs, picks an appropriate quantization, and runs inference locally. You don't need to know what quantization means. You just run it.

**llamdrop will always be completely free. It cannot be sold. Ever.**
That's not a promise — it's written into the license (GPL v3).

---

## Who is this for?

This project was born from a real experience — spending hours trying to run local AI on a phone with no PC, no budget, and no guidance. Dozens of crashes, incompatible models, and RAM errors with no explanation.

llamdrop is for **anyone on low-end or budget hardware** who keeps getting left out:

- 📱 **Phone users** — Android via Termux, no PC needed
- 💻 **Old laptop owners** — give older Intel/AMD/ARM hardware a local AI workflow
- 🍓 **Raspberry Pi / SBC users** — Pi 4, Pi 5, Orange Pi, etc.
- 🎮 **Console / embedded Linux users** — if it runs Linux, llamdrop runs on it
- 🌍 **Users in regions** where $20/month is not a small amount
- 🧑‍🎓 **Students and self-learners** wanting to experiment with AI for free
- 🔧 **Developers and tinkerers** who want to test local AI on constrained hardware

**If you've ever given up trying to run local AI because it was too complicated, crashed too many times, or cost too much — this is for you.**

---

## Quick Install

**Android (Termux) / Linux / Raspberry Pi:**

```bash
curl -fsSL https://github.com/DeVenLucaz/llamdrop/releases/latest/download/install.sh | bash
```

Then run:

```bash
llamdrop
```

Two commands. No compilation. No configuration. No account needed.

> **Release-pinned by default:** Both `install.sh` and `llamdrop update` pull strictly from the latest published [GitHub Release](https://github.com/DeVenLucaz/llamdrop/releases/latest) rather than unreleased commits on `main`. Set `LLAMDROP_RELEASE_TAG=v0.10.5` before running the installer to target a specific tag.

---

## Features

### Device Intelligence
- 🔍 **Full device profiling** — reads RAM, swap/zram (`Effective RAM`), CPU model, core layout (big.LITTLE aware), CPU flags (`AVX2` / `AVX512` / `NEON`), GPU vendor, storage, and Android SoC/API level
- 🖥️ **5-tier classification** — **Micro** (`< 2 GB`), **Low** (`2–4 GB`), **Low-Mid** (`4–6 GB`), **Mid** (`6–12 GB`), **High** (`12 GB+`) — auto-configures threads, context, batch size, `mmap`, and flash attention per tier
- 🧠 **Backend auto-selection** — picks the right backend for each platform/GPU (`llama-cpp` Termux pkg on Android, CUDA / ROCm / Vulkan / IPEX-LLM or AVX2/AVX-512 CPU builds on Linux)
- ⚡ **Dynamic Backend Probing** — runs a 10-second micro-benchmark with a 15M dummy model on first boot to compare CPU vs Vulkan and save the fastest stable backend
- 👋 **First-launch Device Profile** — shows a one-time specs card with detected hardware, tier, runtime flags, and model recommendations

### Model Browser & Download
- 📋 **Smart model browser** — two modes:
  - ✅ **Verified catalog** — 26 curated open-weight models across 5 tiers filtered to your hardware, with `[C]` Category (`chat`, `coding`, `reasoning`, `multilingual`, `fast`, `math`), `[P]` Provider, and `[U]` Unhide Unsupported toggles
  - 🔎 **Live HuggingFace search** — search trending GGUF models on HuggingFace or paste a direct HuggingFace repo/file URL
- ⬇️ **Resilient downloader** — HTTP Range auto-resume (`wget` / `urllib`), up to 5 automatic retries, free-space check before download, and byte-size verification (plus `.sha256` verification on `llama.cpp` release archives in `install.sh`)
- 🎯 **Smart quantization** — selects the best fitting variant (`Q8_0` through `IQ2_M` / `Q2_K`) based on *live* available RAM at download time
- 🧩 **IQ quant support** — `IQ3_M` and `IQ2_M` variants for tighter RAM footprints, with Vulkan offloading automatically disabled for `IQ` quants
- 📊 **Benchmark scores** — tokens/second recorded per model (rolling average over the last 5 runs)
- 🗂️ **Cancelled & partial cleanup** — incomplete downloads are removed immediately on `Ctrl+C`, and `llamdrop doctor --cleanup` removes orphaned partials

### Chat & Inference
- 🤖 **Ollama backend** — auto-detected when Ollama is running locally, with hardware-aware tuning and model pulling inside the TUI
- 💬 **Stable chat** — RAM-aware automatic context trimming prevents OOM crashes while preserving the opening exchange
- 🦙 **Live thinking indicator** — non-blocking animated spinner while generating responses
- 🎯 **Prompt format auto-detect** — ChatML, Llama 3, Gemma, and Phi-3 templates matched automatically
- 📂 **File context** — attach a `.txt`, `.md`, `.pdf` (`pdfminer.six` optional or ASCII fallback), `.csv`, `.json`, or code file to your conversation before chatting
- 💾 **Session save/load/delete** — sessions stored in `~/.llamdrop/sessions/`, auto-saved every 5 exchanges (10 messages), delete with `D<number>`
- 📤 **Chat export** — `/export` saves markdown conversations directly to Downloads (or `~/.llamdrop/exports`)
- 🧹 **Clean output pipeline** — strips `llama.cpp` banners, timing stats, duplicate lines, and format tags

### Security, Diagnostics & UX
- 🔒 **Boundary validation & path safety** — centralized validation (`modules/validation.py`) checks HuggingFace repo IDs, HTTPS/HuggingFace URLs, filenames, session names, and safe path containment (`resolve_safe_path`)
- 🩺 **Auto-healing Doctor** — `llamdrop doctor` checks `llama-cli` + self-test, RAM/zram, disk space, directories, `models.json`, GitHub + HuggingFace reachability, Python version, Ollama, Termux storage, partial `.gguf` files, `config.json` schema, and benchmarks; press `[F]` to attempt auto-repair from the latest release
- 🆙 **Release-pinned updates & engine updates** — `llamdrop update` pulls only published GitHub Releases; `Update Engine` updates `llama.cpp` independently from Python scripts
- ⚙️ **Interactive Config & hot-reload** — inspect and edit `~/.llamdrop/config.json` inside the TUI (`threads`, `context_size`, `batch_size`, `max_tokens`, `temperature`, `system_prompt`, `auto_save_sessions`, `warn_battery_below`, `backend`, `allow_thermal_melt`), reset any key with `auto` or `[R]`, with mtime-aware hot-reload
- ⚠️ **Live RAM bar & 🔋 Battery monitor** — colour-coded live RAM status, battery percentage + per-inference battery drop tracking, and configurable low-battery warning
- 📝 **Structured logging** — rotating log file at `~/.llamdrop/logs/llamdrop.log` with safe fallback (`LLAMDROP_LOG_LEVEL`, `LLAMDROP_LOG_FILE`, `LLAMDROP_DISABLE_FILE_LOG`)
- 📂 **Device GGUF scanner** — background scan discovers existing GGUF models stored across your device
- 🌐 **Multi-language Curses TUI** — English, Hindi, Spanish, Portuguese, and Arabic

---

## Model Catalog

**Current curated catalog (26 open-weight models in [`models.json`](models.json) across 5 hardware tiers):**

| Tier | Device RAM | Representative Catalog Models |
|---|---|---|
| Micro | `< 2 GB` | SmolLM2 135M / 360M / 1.7B, Qwen3 0.6B / 1.7B, Gemma 3 1B |
| Low | `2 – 4 GB` | Qwen2.5 1.5B / Coder 1.5B, Llama 3.2 1B, DeepSeek R1 Distill 1.5B, Phi-4 Mini 3.8B, Qwen3 4B, Gemma 3 4B, Aya Expanse 8B |
| Low-Mid | `4 – 6 GB` | SmolLM3 3B, Llama 3.2 3B, Qwen2.5 3B / Coder 3B, Mistral 7B v0.3, DeepSeek R1 Distill 7B |
| Mid | `6 – 12 GB` | Llama 3.1 8B, Qwen2.5 7B / Coder 7B, Qwen3 8B, Gemma 3 12B, Mistral NeMo 12B |
| High | `12 GB+` | 7B–12B catalog models at higher quantizations (`Q6_K` / `Q8_0`), or larger GGUF models via HuggingFace search / `[U]` unhide |

All curated models are downloadable from HuggingFace without login or account. The browser automatically hides models outside your device's tier — press `[U]` to unhide larger models or use **Search HuggingFace** for any public GGUF repository or direct URL.

---

## Usage & Development

### CLI Commands

```bash
llamdrop                   # Launch interactive TUI
llamdrop specs             # Print detected hardware profile and tier (aliases: info, hardware)
llamdrop doctor            # Check install health (alias: check; press F to auto-fix)
llamdrop doctor --cleanup  # Remove orphaned partial model downloads
llamdrop update            # Update to the latest published GitHub Release
llamdrop version           # Show current version (--version / -v)
llamdrop help              # Show CLI usage (--help / -h)
```

**Chat commands:** `/help` `/save` `/export` `/clear` `/trim` `/ram` `/quit` (aliases: `/exit`, `/q`)

**TUI browser shortcuts:** `[C]` Category filter · `[P]` Provider filter · `[U]` Unhide models exceeding RAM · `[Q]` Quit

### Local Setup, Testing & Container Onboarding

Core runtime uses the **Python 3.10+ standard library only** (`pdfminer.six` is optional for PDF file context).

```bash
git clone https://github.com/DeVenLucaz/llamdrop.git
cd llamdrop
pip install -e .                 # Optional: pip install -e ".[pdf]" for PDF extraction
LLAMDROP_DISABLE_FILE_LOG=1 python3 -m unittest discover -s tests -v

# Dev, lint, typecheck, security & coverage checks (matches CI):
pip install -r requirements-dev.txt
ruff check llamdrop.py modules tests
mypy
bandit -c pyproject.toml -r llamdrop.py modules -ll
pip-audit -r requirements.txt -r requirements-dev.txt
LLAMDROP_DISABLE_FILE_LOG=1 pytest --cov --cov-fail-under=45
```

**Containers & environment variables:**
- **Docker:** `docker build -t llamdrop . && docker run --rm llamdrop` (defaults to `python3 llamdrop.py specs`; see [`Dockerfile`](Dockerfile))
- **VS Code Dev Container:** Configured in [`.devcontainer/devcontainer.json`](.devcontainer/devcontainer.json) with Python, Ruff, and Mypy extensions
- **Environment variables:** Documented in [`.env.example`](.env.example) (`LLAMDROP_LOG_LEVEL`, `LLAMDROP_LOG_FILE`, `LLAMDROP_DISABLE_FILE_LOG`, `LLAMDROP_RELEASE_TAG`)

For additional guides and project docs, see the [Wiki](https://github.com/DeVenLucaz/llamdrop/wiki), [CHANGELOG.md](CHANGELOG.md), [DEVICES.md](docs/DEVICES.md), [CONTRIBUTING.md](docs/CONTRIBUTING.md), and [SECURITY.md](SECURITY.md).

---

## Supported Platforms

| Platform | Status | Notes |
|---|---|---|
| Android via Termux | 🎯 Primary test platform | Built and tested here first |
| Linux laptop / desktop | ✅ Fully supported | Any distro (Arch / Fedora / Debian / Ubuntu), x86_64 or ARM64 |
| Raspberry Pi 4 / 5 | ✅ Fully supported | ARM64 |
| Windows (WSL2) | 🔄 Supported in Linux mode | Dedicated WSL detection built in |
| Chromebook (Linux mode) | 🔄 Should work | ARM64 or x86_64 |
| Orange Pi / SBC | 🔄 Should work | ARM64 Linux |
| macOS | ❌ Dropped in v0.10.0 | Use Ollama / LM Studio instead |
| Windows (native) | ❌ Dropped in v0.10.0 | Use WSL2 or LM Studio / Ollama instead |
| iOS | ❌ Not supported | No native terminal environment |

---

## Project Structure

```
llamdrop/
├── llamdrop.py                      # Main entry point + CLI (specs, doctor, update, version, help)
├── install.sh                       # One-line release-pinned installer (Linux/Termux/RPi)
├── models.json                      # Verified model catalog (26 models across 5 tiers)
├── pyproject.toml                   # PEP 621 metadata + ruff/mypy/bandit/pytest/coverage config
├── requirements.txt                 # Runtime dependency manifest (stdlib only)
├── requirements-dev.txt             # Dev & CI tooling (pytest, pytest-cov, ruff, mypy, bandit, pip-audit)
├── requirements.lock                # Runtime dependency lockfile
├── .env.example                     # Optional runtime & installer environment variables
├── Dockerfile                       # Minimal containerized test/CLI image
├── .dockerignore                    # Container build exclusions
├── .devcontainer/
│   └── devcontainer.json            # Pre-configured VS Code Dev Container
├── .github/
│   ├── dependabot.yml               # Weekly pip & github-actions dependency updates
│   └── workflows/
│       ├── code-check.yml           # Syntax, imports, ruff, mypy, bandit, pip-audit, unittest, pytest coverage gate
│       ├── release-validation.yml   # Release tag verification, tests & install.sh release asset upload
│       └── test-linux.yml           # Automated Linux installer smoke tests
├── CHANGELOG.md                     # Full release changelog
├── CODE_OF_CONDUCT.md               # Contributor Code of Conduct
├── SECURITY.md                      # Supported versions & vulnerability reporting policy
├── LICENSE                          # GNU GPL v3.0 license
├── LTS_V1.md                        # LLAMdrop 1.0 LTS master plan
├── modules/                         # Focused single-responsibility runtime modules (<500 LOC each)
│   ├── README.md                    # Module index and responsibilities
│   ├── __init__.py                  # Package marker
│   ├── logger.py                    # Rotating file logger (~/.llamdrop/logs/llamdrop.log)
│   ├── validation.py                # Input validation & path traversal guards
│   ├── tui_menu.py                  # Curses main menu rendering and banner helpers
│   ├── views.py                     # Interactive sub-screens (HF search, device, models, sessions, Ollama)
│   ├── specs.py                     # Device tier classification, backend selection, runtime flags
│   ├── specs_types.py               # Platform, Tier, Backend, GPUVendor, DeviceProfile types
│   ├── hw_detect.py                 # OS, RAM, CPU topology/flags, GPU, Android, and storage probes
│   ├── specs_format.py              # Device profile card & model recommendation formatting
│   ├── device.py                    # Hardware detection bridge + legacy dict compatibility
│   ├── browser.py                   # Model browser — verified catalog + category/provider/unhide filters
│   ├── downloader.py                # Smart variant selection, GGUF scanner & download orchestration
│   ├── download_transport.py        # wget/urllib HTTP Range transfer, retries, progress bar
│   ├── launcher.py                  # llama.cpp binary discovery, Vulkan/mmap/IQ-quant launch flags
│   ├── prober.py                    # Dynamic CPU vs Vulkan micro-benchmark prober
│   ├── chat.py                      # Interactive chat loop, session persistence, RAM trimming
│   ├── chat_ui.py                   # Chat header, slash-command help, markdown export, exit prompt
│   ├── prompts.py                   # ChatML/Llama3/Gemma/Phi3 prompt builders & output cleaning
│   ├── inference.py                 # Non-blocking llama-cli runner, spinner, RAM watcher, dispatch
│   ├── ram_monitor.py               # Live RAM tracking and dashboard formatting
│   ├── hf_search.py                 # Live HuggingFace search & direct repo/URL GGUF parser
│   ├── i18n.py                      # Multi-language UI strings (EN/HI/ES/PT/AR)
│   ├── updater.py                   # Release-pinned self-update, engine update & catalog refresh
│   ├── benchmarks.py                # Tokens/sec benchmark storage (rolling average, 5 runs)
│   ├── doctor.py                    # Diagnostics summary, partial cleanup & interactive auto-fix
│   ├── doctor_checks.py             # Binary, RAM, storage, directory, catalog & network checks
│   ├── config.py                    # Validated ~/.llamdrop/config.json with mtime hot-reload
│   ├── battery.py                   # Battery monitoring & per-inference drop tracking
│   ├── filecontext.py               # File attachment loader for focused chat context
│   └── backends/
│       ├── __init__.py              # Backends package
│       └── ollama.py                # Local Ollama HTTP API backend
├── tests/                           # Offline unittest/pytest suite (58 tests)
└── docs/
    ├── CONTRIBUTING.md              # Contributor & developer guidelines
    └── DEVICES.md                   # Community device compatibility list
```

---

## Roadmap

### v0.10.0 – v0.10.2 — LTS Core Pivot & CLI/Installer Fixes
- [x] **Dropped Desktop/macOS/Windows** — hyper-focused on Android/Termux, Linux, and SBCs
- [x] **Dynamic Hardware Prober** — 10-second micro-benchmark selecting fastest stable CPU vs Vulkan backend
- [x] **Curated Catalog & TUI Filters** — pruned catalog to 26 models with `[C]` category, `[P]` provider, and `[U]` unhide toggles
- [x] **Auto-Heal Doctor & Engine Updates** — `[F]` auto-repair and independent `llama.cpp` updates
- [x] **Installer & CLI Fixes** — Vulkan x86_64 asset resolution, Fish/Arch PATH setup, and `llamdrop specs` CLI

### v0.10.3 – v0.10.4 — Modularity & Release-Pinned Distribution
- [x] **Modular Split (<500 LOC)** — extracted focused UI, hardware, transport, prompt, and diagnostic modules
- [x] **Packaging & Logging** — added `pyproject.toml`, `requirements-dev.txt`, rotating file logger, and typed exception handling
- [x] **Release-Pinned Installer & Self-Updater** — pinned `install.sh`, `llamdrop update`, and doctor repairs strictly to published GitHub Releases

### v0.10.5 — Hardening, Security & Onboarding (Current)
- [x] **Boundary Validation (`modules/validation.py`)** — validated HF repos, URLs, filenames, sessions, and safe path containment
- [x] **CI Security & Quality Gates** — `bandit`, `pip-audit`, 10-module `mypy`, `ruff`, Dependabot, and `--cov-fail-under=45`
- [x] **Expanded Tests & Onboarding** — 58 offline unit tests, `.env.example`, `Dockerfile`, `.dockerignore`, and VS Code DevContainer

### v1.0 — LTS Final
- [ ] Web-based model catalog (GitHub Pages)
- [ ] Community device profile submissions
- [ ] `/doc` command — document chat with chunking (no vector DB needed)
- [ ] llamdrop server mode — run on phone, access from browser on WiFi
- [ ] Multiple file context — attach more than one file to a conversation

---

## Contributing

You don't need to be a developer to contribute:

- 📲 **Test a model** on your device → open a PR to update `models.json`
- 🌐 **Translate** the UI into your language
- 📝 **Write a setup guide** for your specific device in `docs/DEVICES.md`
- 🐛 **Report a crash** via GitHub Issues
- ⭐ **Star this repo** — it helps others find it when they need it most

See [CONTRIBUTING.md](docs/CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), and [SECURITY.md](SECURITY.md) for full details.

---

## License

**GNU General Public License v3.0** — see [LICENSE](LICENSE)

- ✅ Free to use forever
- ✅ Free to modify and share
- ❌ Cannot be sold
- ❌ Cannot be made closed-source
- ❌ Cannot be put behind a paywall

**llamdrop will always be free. That is non-negotiable.**

---

## The Story

> This project started because one vibe-coder spent hours trying to run local AI on an Oppo F19 Pro+ with no PC and no budget. Dozens of crashes. Models that were incompatible. RAM errors with no explanation. When it finally worked — with a tiny 1.5B model running in Termux — the thought was: nobody should have to go through all of that just to get started.
>
> llamdrop is the tool that should have existed already.

Built by [@DeVenLucaz](https://github.com/DeVenLucaz) and contributors.
If llamdrop helped you, star the repo and share it with someone who needs it.
