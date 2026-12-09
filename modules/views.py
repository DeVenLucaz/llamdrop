"""
llamdrop - views.py
Interactive sub-screens: HuggingFace search, device info, local models, sessions, help, Ollama.
"""

from __future__ import annotations

import curses
import os
import time

try:
    from browser import run_browser
    from chat import list_sessions, load_session, run_chat
    from downloader import get_all_gguf_files, get_downloaded_models
    from hf_search import search_hf_models
    from i18n import t
    from logger import get_logger
    from ram_monitor import print_ram_dashboard
    from tui_menu import BOLD, CYAN, GREEN, RED, YELLOW, c, print_banner
except ImportError:
    from modules.browser import run_browser
    from modules.chat import list_sessions, load_session, run_chat
    from modules.downloader import get_all_gguf_files, get_downloaded_models
    from modules.hf_search import search_hf_models
    from modules.i18n import t
    from modules.logger import get_logger
    from modules.ram_monitor import print_ram_dashboard
    from modules.tui_menu import BOLD, CYAN, GREEN, RED, YELLOW, c, print_banner

try:
    from specs import format_device_profile, format_model_recommendations
    _SPECS_OK = True
except ImportError:
    try:
        from modules.specs import format_device_profile, format_model_recommendations
        _SPECS_OK = True
    except ImportError:
        _SPECS_OK = False

_log = get_logger(__name__)


def show_hf_search(device_profile, version: str = "0.10.3"):
    """Prompt for a HuggingFace query and launch the curses result browser."""
    os.system("clear")
    print_banner(version)
    print(c(BOLD, f"  {t('menu_search')}\n"))
    print(c(YELLOW, f"  {t('unverified_warn')}\n"))

    try:
        query = input(f"  {t('search_prompt')}").strip()
    except (EOFError, KeyboardInterrupt):
        return None

    if not query:
        return None

    print(f"\n  {t('searching')}")
    results = search_hf_models(query, device_profile, limit=20)
    if not results:
        print(f"\n  {t('search_none')}")
        input(f"\n  {t('press_enter_back')}")
        return None

    print(f"\n  Found {len(results)} compatible models. Opening browser...\n")
    time.sleep(1)
    return curses.wrapper(run_browser, results, device_profile)


def show_device_info(device_profile, vulkan_info=None, version: str = "0.10.3") -> None:
    """Display the hardware profile card, model recommendations, and live RAM."""
    os.system("clear")
    print_banner(version)
    print(c(BOLD, f"  {t('menu_device')}\n"))

    if _SPECS_OK:
        try:
            card = format_device_profile(device_profile)
            for line in card.splitlines():
                print("  " + line if not line.startswith("  ") else line)

            print(c(BOLD, "\n  MODEL RECOMMENDATIONS"))
            for line in format_model_recommendations(device_profile).splitlines():
                if line.strip().startswith("★"):
                    print(c(GREEN, line))
                elif line.strip().startswith("⚠"):
                    print(c(YELLOW, line))
                else:
                    print(line)

            print("")
            print_ram_dashboard()
            input(f"  {t('press_enter_back')}")
            return
        except (AttributeError, TypeError, ValueError) as exc:
            _log.warning("specs formatting fallback triggered: %s", exc)
            print(c(YELLOW, f"  (specs.py error: {exc} — falling back)\n"))

    if hasattr(device_profile, "ram_total_gb"):
        platform_str = device_profile.platform
        chip = device_profile.cpu_model
        cores = device_profile.cpu_cores
        arch = device_profile.cpu_arch
        ram_total = device_profile.ram_total_gb
        ram_free = device_profile.ram_avail_gb
        swap_free = device_profile.swap_free_gb
        ram_eff = device_profile.ram_effective_gb
        stor_free = device_profile.storage_free_gb
        stor_total = device_profile.storage_total_gb
        threads_val = device_profile.threads
        ctx_val = device_profile.ctx_size
        batch_val = device_profile.batch_size
        backend_val = device_profile.backend
    else:
        ram = device_profile.get("ram", {})
        cpu = device_profile.get("cpu", {})
        stor = device_profile.get("storage", {})
        platform_str = device_profile.get("platform", "unknown")
        chip = cpu.get("chip", "Unknown")
        cores = cpu.get("cores", "?")
        arch = cpu.get("arch", "?")
        ram_total = ram.get("total_gb", "?")
        ram_free = ram.get("available_gb", "?")
        swap_free = ram.get("swap_free_gb", 0)
        ram_eff = ram.get("effective_avail_gb", "?")
        stor_free = stor.get("free_gb", "?")
        stor_total = stor.get("total_gb", "?")
        threads_val = device_profile.get("optimal_threads", "?")
        ctx_val = device_profile.get("safe_context", "?")
        batch_val = device_profile.get("safe_batch", "?")
        backend_val = device_profile.get("recommendation", {}).get("backend", "llama.cpp")

    print(f"  Platform  : {platform_str}")
    print(f"  Chip      : {chip}")
    print(f"  Cores     : {cores}")
    print(f"  Arch      : {arch}")
    print(f"  RAM total : {ram_total} GB")
    print(f"  RAM free  : {ram_free} GB")
    if swap_free and float(swap_free) > 0:
        print(f"  Swap/zram : {swap_free} GB free")
        print(f"  Effective : {ram_eff} GB")
    print(f"  Storage   : {stor_free} GB free / {stor_total} GB")

    print("")
    print(c(BOLD, "  GPU / Acceleration:"))
    if vulkan_info and vulkan_info.get("available"):
        print(c(GREEN, f"  Vulkan    : ✓ {vulkan_info['gpu_type']}"))
    else:
        note = (vulkan_info or {}).get("note", "CPU only")
        print(c(YELLOW, f"  GPU       : ✗ {note}"))

    print("")
    print(c(BOLD, "  Runtime flags:"))
    print(f"  Threads   : {threads_val}")
    print(f"  Context   : {ctx_val} tokens")
    print(f"  Batch     : {batch_val}")
    print(f"  Backend   : {backend_val}")

    print("")
    print_ram_dashboard()
    input(f"  {t('press_enter_back')}")


def show_downloaded_models(device_profile, version: str = "0.10.3"):
    """List managed and discovered local GGUF models, allowing launch or deletion."""
    while True:
        os.system("clear")
        print_banner(version)

        managed = get_downloaded_models()
        print("  Scanning for GGUF files on your device...", end="", flush=True)
        try:
            all_files = get_all_gguf_files()
        except OSError as exc:
            _log.warning("GGUF scan failed: %s", exc)
            all_files = []
        print(" done\n")

        managed_paths = {m["path"] for m in managed}
        external = [f for f in all_files if f["path"] not in managed_paths]
        combined = managed + external

        if not combined:
            print(f"  {t('no_models')}")
            print(f"  {t('go_to_browse')}\n")
            input(f"  {t('press_enter_back')}")
            return None

        print(c(BOLD, f"  {t('menu_mymodels')}:\n"))
        if managed:
            print(c(CYAN, "  ── llamdrop managed ─────────────────────────────────"))
            for i, m in enumerate(managed):
                print(f"  [{i + 1}] {m['filename']}  ({m['size_gb']}GB)")

        if external:
            offset = len(managed)
            print(c(CYAN, "\n  ── found on phone ───────────────────────────────────"))
            for i, m in enumerate(external):
                print(f"  [{offset + i + 1}] {m['filename']}  ({m['size_gb']}GB)  📁 {m['path']}")

        print("")
        print(c(CYAN, "  Enter number to chat, X+number to delete (e.g. X1), or 0 to go back: "), end="")
        try:
            raw = input().strip()
        except (ValueError, EOFError):
            return None

        if not raw or raw == "0":
            return None

        if raw.upper().startswith("X"):
            try:
                idx = int(raw[1:]) - 1
                if 0 <= idx < len(managed):
                    target = managed[idx]
                    print(f"\n  Delete '{target['filename']}' ({target['size_gb']}GB)? (y/N): ", end="")
                    if input().strip().lower() == "y":
                        try:
                            os.remove(target["path"])
                            print(c(GREEN, f"  ✓ Deleted {target['filename']}"))
                        except OSError as exc:
                            print(c(RED, f"  ✗ Could not delete: {exc}"))
                        time.sleep(0.8)
                    continue
                if idx < len(combined):
                    print(c(YELLOW, "  External models can only be deleted from your file manager."))
                    time.sleep(1.2)
                    continue
                print(c(RED, "  Invalid number"))
                time.sleep(0.8)
                continue
            except (ValueError, IndexError):
                print(c(RED, "  Invalid input. Use X1, X2 etc."))
                time.sleep(0.8)
                continue

        try:
            choice = int(raw)
        except ValueError:
            print(c(RED, "  Invalid input"))
            time.sleep(0.8)
            continue

        if choice < 1 or choice > len(combined):
            print(c(RED, "  Invalid number"))
            time.sleep(0.8)
            continue
        return combined[choice - 1]


def show_sessions(version: str = "0.10.3"):
    """List saved chat sessions for resuming or deleting."""
    while True:
        os.system("clear")
        print_banner(version)
        sessions = list_sessions()

        if not sessions:
            print(f"  {t('no_sessions')}\n")
            input(f"  {t('press_enter_back')}")
            return None, None

        print(c(BOLD, f"  {t('menu_resume')}:\n"))
        for i, sess in enumerate(sessions):
            print(f"  [{i + 1}] {sess['model']}  ·  {sess['turns']} messages  ·  {sess['saved_at']}")

        print("")
        print(c(CYAN, "  Enter number to resume, D+number to delete (e.g. D2), or 0 to go back: "), end="")
        try:
            raw = input().strip()
        except (ValueError, EOFError):
            return None, None

        if not raw or raw == "0":
            return None, None

        if raw.upper().startswith("D"):
            try:
                idx = int(raw[1:]) - 1
                if 0 <= idx < len(sessions):
                    target = sessions[idx]
                    print(f"\n  Delete '{target['model']}' · {target['saved_at']}? (y/N): ", end="")
                    if input().strip().lower() == "y":
                        try:
                            os.remove(target["path"])
                            print(c(GREEN, "  ✓ Session deleted"))
                        except OSError as exc:
                            print(c(RED, f"  ✗ Could not delete: {exc}"))
                        time.sleep(0.8)
                    continue
                print(c(RED, "  Invalid number"))
                time.sleep(0.8)
                continue
            except (ValueError, IndexError):
                print(c(RED, "  Invalid input. Use D1, D2 etc."))
                time.sleep(0.8)
                continue

        try:
            choice = int(raw)
        except ValueError:
            print(c(RED, "  Invalid input"))
            time.sleep(0.8)
            continue

        if choice < 1 or choice > len(sessions):
            print(c(RED, "  Invalid number"))
            time.sleep(0.8)
            continue

        return load_session(sessions[choice - 1]["path"])


def show_help(version: str = "0.10.3") -> None:
    """Display interactive quick-start guide and chat commands."""
    os.system("clear")
    print_banner(version)
    print(c(BOLD, f"  {t('menu_help')}:\n"))
    print("  1. Go to 'Browse & download' → find a model for your device")
    print("  2. Pick a model — only ones that fit your RAM are shown")
    print("  3. Download it — quantization is chosen automatically")
    print("  4. Go to 'Start chatting' → pick your model")
    print("  5. Chat! Type your message and press Enter\n")
    print(c(BOLD, "  Or search HuggingFace for any GGUF model:"))
    print("  Go to 'Search HuggingFace' → type a keyword → browse results")
    print(c(YELLOW, "  ⚠ Search results are unverified — RAM is estimated only\n"))
    print(c(BOLD, "  Chat commands:\n"))
    print(f"  {t('cmd_save')}")
    print(f"  {t('cmd_clear')}")
    print(f"  {t('cmd_ram')}")
    print("  /trim   — manually trim old context to free RAM")
    print(f"  {t('cmd_quit')}\n")
    print(c(BOLD, "  Tips:\n"))
    print("  • Close other apps before chatting to free up RAM")
    print("  • If the model crashes, try a smaller model or Tier 1")
    print("  • llamdrop auto-saves every 5 exchanges (10 messages)")
    print("  • Context is trimmed automatically when RAM gets low")
    print("  • Use 'My downloaded models' to find GGUFs already on your phone\n")
    input(f"  {t('press_enter_back')}")


def show_ollama_chat(device_profile, version: str = "0.10.3") -> None:
    """Pick or pull a local Ollama model and start chatting."""
    os.system("clear")
    print_banner(version)
    print(c(BOLD, "  🤖 Ollama Chat\n"))

    try:
        from backends.ollama import list_models, pull_model
    except ImportError:
        print(c(RED, "  ✗ Ollama backend not found. Run: llamdrop update"))
        input(f"\n  {t('press_enter_back')}")
        return

    models = list_models()
    if not models:
        print(c(YELLOW, "  No Ollama models pulled yet."))
        print("  Suggested models for your device:")
        print("    ollama pull qwen2.5:3b     (good general model)")
        print("    ollama pull llama3.2:3b    (great instruction following)")
        print("    ollama pull phi3:mini      (very fast, low RAM)\n")
        try:
            model_name = input("  Enter model name to pull now (or Enter to cancel): ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if not model_name:
            return
        print(f"\n  Pulling {model_name}...")
        success, msg = pull_model(model_name, on_progress=lambda line: print(f"  {line}"))
        if not success:
            print(c(RED, f"  ✗ {msg}"))
            input(f"\n  {t('press_enter_back')}")
            return
        models = list_models()

    print(c(CYAN, "  Available Ollama models:\n"))
    for i, m in enumerate(models):
        print(f"  [{i}] {m}")
    print()
    try:
        idx = int(input(f"  Select model (0-{len(models) - 1}): ").strip())
        if not (0 <= idx < len(models)):
            raise ValueError
        selected_model = models[idx]
    except (ValueError, EOFError, KeyboardInterrupt):
        print(c(YELLOW, "  Cancelled."))
        input(f"\n  {t('press_enter_back')}")
        return

    run_chat(
        cmd=[],
        model_name=selected_model,
        device_profile=device_profile,
        prompt_format="chatml",
        ollama_model=selected_model,
    )
