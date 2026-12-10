# The Evolution of llamdrop: From `v0.3.0` to `v0.10.5` 🦙

> **Twelve releases. Seven months. One relentless mission:** put real local AI onto everyday phones, aging laptops, and Raspberry Pis — **free forever, zero cloud dependency, zero struggle.**

What started as a scrappy **18-file terminal prototype** built to survive out-of-memory crashes on a single Android phone has grown into a **release-pinned, security-audited, modular AI runtime manager** backed by **58 automated tests**, **CodeQL + Bandit + pip-audit security gates**, container onboarding, and hardware self-benchmarking.

Choose the version you want to read below:
- **[Part 1 — Technical Edition](#part-1--technical-edition-engineering--architecture-report)** (for engineers, reviewers, and contributors)
- **[Part 2 — Simple Language Edition](#part-2--simple-language-edition-the-story-in-plain-english)** (zero jargon, straight from day one to today)

---

## By the Numbers: `v0.3.0` vs. `v0.10.5`

Measured directly from git tag `v0.3.0` (first published GitHub Pre-release) and `v0.10.5` (`main` at commit `5686eef`):

| Metric | Then (`v0.3.0` Pre-release) | Now (`v0.10.5` + `main`) | Growth |
|---|---:|---:|---|
| **GitHub Releases** | `1` (pre-release) | `12` releases (`v0.3.0` → `v0.10.5`) | **12×** release cadence |
| **Tracked Repository Files** | `18` files | `95` files *(at `5686eef`)* | **5.3×** more complete repo |
| **Python Runtime Modules (`*.py`)** | `10` files (`llamdrop.py` + `9` modules) | `32` files (`llamdrop.py` + `31` module/package files) | **3.2×** modular architecture |
| **Production Codebase LOC** | `2,819` lines (`2,602` Py + `217` Bash) | `9,275` lines (`8,673` Py + `602` Bash) | **3.3×** core engineering |
| **Offline Automated Test Suite** | `0` tests (`0` test files) | `58` tests across `13` files (`1,481` test LOC) | **0 → 58** verified tests |
| **CI Statement Coverage** | Unmeasured (`0%` automated) | `47.20%` (`--cov-fail-under=45` enforced) | Automated regression gate |
| **CI / DevSecOps Workflows** | `0` workflows | `3` workflows + `CodeQL` + `Dependabot` | Full automated CI/CD & security |
| **Curated Model Catalog (`models.json`)** | `12` models (`3` coarse tiers) | `26` models (`5` calibrated RAM tiers) | **2.2×** curated models |
| **Open Code-Scanning Alerts** | Unscanned | `0` open alerts (all workflows least-privilege) | Hardened CI posture |

---

# Part 1 — Technical Edition (Engineering & Architecture Report)

## 1. Executive Summary: From Script Bundle to Hardened Platform

When `v0.3.0` shipped as an early pre-release roughly seven months ago, `llamdrop` proved a simple hypothesis: a pure-Python CLI/TUI wrapper over prebuilt `llama.cpp` binaries could install and run quantized GGUF models directly inside Android Termux without compilation. At that stage, the repository held just **18 files** (`2,819` lines of Python and Bash), shipped zero tests, ran zero CI checks, pulled updates from raw repository paths, and grouped devices into three broad buckets.

By **`v0.10.5`** (following `v0.10.0` LTS Core Pivot, `v0.10.1–v0.10.2` installer/CLI fixes, `v0.10.3` architectural modularization, and `v0.10.4` release pinning), the project had undergone a complete engineering transformation across five core axes: **modular architecture**, **empirical hardware intelligence**, **supply-chain release pinning**, **defense-in-depth boundary validation**, and **automated DevSecOps verification**.

---

## 2. Architectural Transformation

### Then (`v0.3.0`): 10 Monolithic Scripts
- Entrypoint (`llamdrop.py`) coupled menu rendering, screen routing, and execution orchestration.
- Single files handled hardware parsing (`device.py`), HTTP downloading + local filesystem scanning (`downloader.py`), inference + prompt templates + terminal UI (`chat.py`), and TUI state (`browser.py`).
- No `pyproject.toml`, no package markers (`modules/__init__.py`), no environment templates, and no centralized logging module (`~/.llamdrop/logs/` did not exist).

### Now (`v0.10.5`): Single-Responsibility Modular Package (`< 500 LOC` per module)
- **Focused Decoupled Modules (`32` Python runtime files):**
  - **UI & Routing:** `llamdrop.py` → `modules/tui_menu.py`, `modules/views.py`, `modules/i18n.py`
  - **Hardware Intelligence:** `modules/specs.py` + `modules/specs_types.py` (`Platform`, `Tier`, `Backend`, `GPUVendor`, `DeviceProfile`) + `modules/hw_detect.py` + `modules/specs_format.py` + legacy compatibility `modules/device.py`
  - **Inference & Chat Pipeline:** `modules/chat.py` + `modules/chat_ui.py` + `modules/prompts.py` + `modules/inference.py` + `modules/ram_monitor.py` + `modules/battery.py` + `modules/filecontext.py` + `modules/benchmarks.py` + `modules/backends/ollama.py`
  - **Discovery & Transport:** `modules/browser.py`, `modules/hf_search.py`, `modules/downloader.py`, `modules/download_transport.py`
  - **Operations & Safety:** `modules/validation.py`, `modules/logger.py`, `modules/doctor.py`, `modules/doctor_checks.py`, `modules/updater.py`, `modules/config.py`
- **Standardized Python Packaging:** PEP 621 `pyproject.toml` (`requires-python = ">=3.10"`, zero required third-party runtime packages, optional `.[pdf]` extra for `pdfminer.six`), `requirements.txt`, `requirements-dev.txt`, and `requirements.lock`.

---

## 3. Hardware Intelligence & Inference Stability

| Capability | `v0.3.0` | `v0.10.5` |
|---|---|---|
| **Hardware Profiling** | Basic chipset lookup (`device.py`) | `DeviceProfile` SSOT capturing SoC translation, core topology (big.LITTLE aware), `AVX2`/`AVX512`/`NEON` flags, GPU vendor, storage, zram/swap effective RAM (`hw_detect.py`) |
| **Tier Granularity** | 3 coarse tiers | 5 calibrated RAM tiers (`Micro <2GB`, `Low 2–4GB`, `Low-Mid 4–6GB`, `Mid 6–12GB`, `High 12GB+`) via `classify_tier()` |
| **Platform Strategy** | Ad-hoc Android/Linux checks | Dedicated LTS focus: Termux ARM64, Arch/CachyOS/Fedora/Debian/Ubuntu, RPi 4/5, WSL2 (`Platform.WSL`), dropping desktop macOS/Windows overhead in `v0.10.0` |
| **Backend Selection** | Static heuristics | **Dynamic Backend Prober (`modules/prober.py`)** runs an empirical 10-second micro-benchmark (`ngl=0` vs `ngl=999`) + automatic `IQ`-quant Vulkan guard (`modules/launcher.py`) + Ollama HTTP auto-detection |
| **OOM & Thermal Protection** | Basic context trimming | Non-blocking inference readers + `_InferenceRamWatcher` polling `/proc/meminfo` every `1.5s` (`LOW <1.5GB` / `CRITICAL <0.8GB` middle-turn trim preserving anchor turns) + battery telemetry (`allow_thermal_melt` override) |
| **Configuration & Telemetry** | Hardcoded / minimal | Schema-validated `~/.llamdrop/config.json` with mtime hot-reload, in-TUI interactive editor, `config_README.txt`, rotating `~/.llamdrop/logs/llamdrop.log` (`LLAMDROP_LOG_LEVEL` / `LLAMDROP_DISABLE_FILE_LOG`) |

---

## 4. Supply-Chain Security, Validation & DevSecOps

Between `v0.10.3` and `v0.10.5`, distribution and boundary safety evolved from prototype convenience into defensive engineering:

- **Release-Pinned Distribution (`v0.10.4`):**
  - Eliminated live-branch drift: `install.sh` (uploaded as an asset on every GitHub Release via `release-validation.yml`), `llamdrop update`, background `models.json` updates, and `llamdrop doctor` repairs all resolve `/releases/latest` (with `/releases/latest` API fallback and tag validation), ensuring uncommitted or work-in-progress `main` changes never reach end users.
  - Binary integrity: `install.sh` verifies `.sha256` checksums on downloaded `llama.cpp` release archives when published and falls back cleanly to CPU tarballs if GPU builds fail.
- **Centralized Boundary Validation (`modules/validation.py`, `v0.10.5`):**
  - Enforced `validate_hf_repo_id()`, `validate_https_url()`, `validate_hf_url()`, `sanitize_filename()`, `validate_session_name()`, and `resolve_safe_path()` across search, downloader, session persistence, and release installer repair paths to block URL spoofing and path traversal.
- **Automated Quality, Security & Supply-Chain Gates:**
  - `.github/workflows/code-check.yml`: enforces `py_compile`, `models.json` schema integrity, AST cross-module export checks, `ruff check`, 10-module `mypy` static type checking, `bandit` SAST scan, `pip-audit` CVE scanning (resolving `PYSEC-2026-1845` via `pytest>=9.0.3`), `unittest`, and `pytest --cov --cov-fail-under=45` (`47.20%` CI coverage across `58` tests).
  - Least-privilege GitHub Actions `GITHUB_TOKEN` scopes (`contents: read` / `{}` / release-scoped `contents: write`) resolving all CodeQL `actions/missing-workflow-permissions` findings (`0` open code-scanning alerts).
  - Weekly `.github/dependabot.yml` automation for both `pip` and `github-actions`, plus `SECURITY.md`, `CODE_OF_CONDUCT.md`, `.env.example`, `Dockerfile`, `.dockerignore`, and `.devcontainer/devcontainer.json`.

---

# Part 2 — Simple Language Edition (The Story in Plain English)

## How a Scrappy Phone Script Grew Into a Rock-Solid AI Companion

Seven months ago, **llamdrop v0.3.0** started with a simple, stubborn idea:

> *"Why do you need an expensive laptop or a $20/month cloud plan just to talk to an AI?"*

Back in **`v0.3.0`**, llamdrop was small, brave, and rough around the edges — just **18 files** held together by hope and terminal scripts. It worked, and for many people on budget Android phones and Raspberry Pis, seeing an AI answer completely offline for the first time felt like magic.

But magic alone crashes when memory runs out.

Over **12 releases**, llamdrop grew up. It didn't just add buttons — it transformed from a hobby experiment into a dependable, self-protecting system that anyone can trust.

---

## Side-by-Side: Day One vs. Today

### 1. From "Guessing Your Phone" → **"Testing Your Hardware Like a Mechanic"**
- **Back in `v0.3.0`:** llamdrop looked up your chip name and put your phone in one of 3 rough buckets (*low, mid, flagship*). Sometimes it guessed too big, and the app crashed halfway through downloading or replying.
- **Today in `v0.10.5`:** llamdrop inspects your exact device — real free RAM, swap/zram boost, fast vs. slow CPU cores, GPU type, and disk space — and puts you in one of **5 smart hardware levels**. Even better: on first launch, it runs a **10-second speed test** comparing your CPU vs. your GPU so it *proves* which one is faster instead of guessing.

### 2. From "Cross Your Fingers During Updates" → **"Safe, Finished Releases Only"**
- **Back in `v0.3.0`:** Running the install script pulled straight from the live development folder. If developers were mid-edit, users could accidentally catch half-finished code.
- **Today in `v0.10.5`:** Every install, self-update (`llamdrop update`), and repair pulls strictly from the **latest finished, tested Release**. While developers build and test new features in the workshop, everyday users only ever receive the clean, verified version.

### 3. From "What Broke?!" → **"One Key to Heal Itself"**
- **Back in `v0.3.0`:** If a file went missing, a download stopped halfway, or a setting broke, you were stuck debugging folders by hand.
- **Today in `v0.10.5`:** `llamdrop doctor` acts like a built-in repair kit. It checks your AI engine, memory, storage, internet links to GitHub & HuggingFace, config settings, and leftover broken downloads (`--cleanup`). If anything is broken, you just **press `[F]`** and llamdrop repairs itself automatically.

### 4. From "Just Chatting" → **"A Full Local AI Toolkit"**
- **Back in `v0.3.0`:** Pick from **12 starter models**, chat, and save sessions.
- **Today in `v0.10.5`:**
  - **26 curated, tested models** (over double the catalog) sorted into 5 tiers — plus filter buttons by **Skill** (`[C]` Chat, Coding, Reasoning, Math), **Maker** (`[P]` Google, Meta, Alibaba, DeepSeek, Microsoft, Mistral), or unlock everything (`[U]`).
  - **Paste any HuggingFace link** or search live for new models the day they launch.
  - **Attach files & PDFs** so the AI can read your notes, code, or documents cleanly.
  - **Stop crashes before they happen:** A live memory guard watches your RAM every 1.5 seconds while the AI thinks, trims old middle messages if space gets tight (while never forgetting how your chat started!), tracks battery drain, and lets power users export chats cleanly to Downloads with `/export`.

### 5. From "Zero Safety Nets" → **"Tested 58 Ways & Audited Every Week"**
- **Back in `v0.3.0`:** **0 automated tests.** Changes went live with manual checks only.
- **Today in `v0.10.5`:** Every single change automatically faces a gauntlet before reaching users: **58 offline tests**, code style checks, type safety checks, security vulnerability scanners (`Bandit`, `pip-audit`, `CodeQL`), strict input guards that block bad download paths or unsafe URLs, and even ready-made Docker setups for developers. And right now: **0 open code-scanning security warnings.**

---

## The Bottom Line

| Yesterday (`v0.3.0`) | Today (`v0.10.5`) |
|---|---|
| A promising 18-file experiment | A 96-file hardened open-source platform |
| 10 scripts doing everything at once | 32 clean, focused, modular Python files |
| 0 automated tests | 58 automated tests + 3 security scanners |
| 12 starter models | 26 curated models + live HuggingFace & direct URLs |
| Installed live development files | Locked to tested, finished Releases |
| **Free forever (GPL v3)** | **Still 100% free forever (GPL v3)** |

> **Started so one person with an affordable Android phone wouldn't get left behind. Built so millions more don't have to.**
