# llamdrop modules

This folder contains the core Python modules for `llamdrop`. Each module focuses on a single responsibility and stays under 500 lines.

| File | Purpose |
|---|---|
| `__init__.py` | Marks `modules` as a standard Python package |
| `logger.py` | Centralized rotating file logger (`~/.llamdrop/logs/llamdrop.log`) with safe fallback |
| `validation.py` | Boundary input validation and path traversal guards for HF repos, URLs, files, and sessions |
| `tui_menu.py` | Curses main menu rendering, ANSI color helpers, and banner display |
| `views.py` | Interactive sub-screens (HuggingFace search, device info, local models, sessions, help, Ollama) |
| `specs.py` | Tier classification, backend selection, profile builder, and runtime flag tuning |
| `specs_types.py` | `Platform`, `Tier`, `Backend`, `GPUVendor`, `DeviceProfile`, and `ModelRecommendation` types |
| `hw_detect.py` | Low-level probes for OS, RAM, CPU topology/flags, GPU, Android metadata, and storage |
| `specs_format.py` | Human-readable device profile card and model recommendation formatting |
| `device.py` | Hardware detection bridge and legacy dict-profile compatibility |
| `browser.py` | Interactive model browser for verified catalog and live search results |
| `downloader.py` | Live-RAM quantization selection, local GGUF scanner, and download orchestration |
| `download_transport.py` | `wget` / `urllib` HTTP transfer, Range resume, and terminal progress bar |
| `launcher.py` | `llama.cpp` binary discovery, Vulkan/mmap/IQ-quant command assembly, launch summary |
| `prober.py` | 10-second micro-benchmark prober comparing CPU vs Vulkan backends |
| `chat.py` | Interactive chat loop, session save/load, and RAM-aware history trimming |
| `chat_ui.py` | Chat header, slash-command help, markdown export, and exit save prompt |
| `prompts.py` | ChatML, Llama 3, Gemma, and Phi-3 prompt builders and response cleaning |
| `inference.py` | Non-blocking `llama-cli` subprocess runner, thinking spinner, RAM watcher, backend dispatch |
| `ram_monitor.py` | Live RAM bar formatting and background monitoring thread |
| `hf_search.py` | Public HuggingFace API search and direct repo/URL GGUF parser |
| `i18n.py` | Multi-language UI translation tables (`en`, `hi`, `es`, `pt`, `ar`) |
| `updater.py` | Background catalog refresh, self-update, and Termux engine updates |
| `benchmarks.py` | Tokens/second parser and rolling 5-run benchmark store |
| `doctor.py` | Diagnostic summary, partial download cleanup, and interactive auto-fix |
| `doctor_checks.py` | Individual checks for `llama-cli`, RAM, storage, directories, catalog, network, Python |
| `config.py` | `~/.llamdrop/config.json` validation, caching with mtime hot-reload, and interactive editor |
| `battery.py` | Android/Linux battery percentage reader and per-inference drop tracker |
| `filecontext.py` | Focused-mode file loader (`.txt`, `.md`, `.pdf`, code) and context-budget truncation |
| `backends/ollama.py` | Local Ollama HTTP API backend with hardware-aware tuning |
