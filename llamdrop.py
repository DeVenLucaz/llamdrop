#!/usr/bin/env python3
"""
llamdrop - Run AI on any device. No PC. No subscription. No struggle.
https://github.com/DeVenLucaz/llamdrop
License: GPL v3 — Free forever. Cannot be sold.
"""

from __future__ import annotations

import curses
import os
import sys

VERSION = "0.10.4"

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(SCRIPT_DIR, "modules"))

from browser import show_browser  # noqa: E402
from chat import run_chat  # noqa: E402
from device import get_device_profile  # noqa: E402
from downloader import (  # noqa: E402
    download_model,
    get_all_gguf_files,
    get_downloaded_models,
    model_is_downloaded,
    smart_pick_variant,
)
from i18n import choose_language_menu, load_language, t  # noqa: E402
from launcher import detect_vulkan, get_launch_summary, launch_model  # noqa: E402
from logger import get_logger  # noqa: E402
from prober import dynamic_probe_backend  # noqa: E402
from tui_menu import (  # noqa: E402
    BLUE,
    BOLD,
    CYAN,
    GREEN,
    RED,
    YELLOW,
    _lookup_prompt_format,
    c,
    get_menu_items,
    print_banner,
    run_main_menu,
)
from updater import get_pending_version_notice, run_background_update  # noqa: E402
from views import (  # noqa: E402
    show_device_info,
    show_downloaded_models,
    show_help,
    show_hf_search,
    show_ollama_chat,
    show_sessions,
)

try:
    from specs import (
        build_device_profile,
        format_device_profile,
        format_model_recommendations,
    )
    _SPECS_OK = True
except ImportError:
    _SPECS_OK = False

try:
    from filecontext import prompt_for_file
except ImportError:
    def prompt_for_file(ctx_size):
        return None, None

try:
    from config import apply_to_device_profile, create_default_config, show_config
except ImportError:
    def apply_to_device_profile(dp):
        return dp

    def show_config():
        print("  Config not available")

    def create_default_config():
        pass

_log = get_logger("llamdrop")

__all__ = [
    "VERSION",
    "c",
    "_lookup_prompt_format",
    "print_banner",
    "get_menu_items",
    "run_main_menu",
    "show_hf_search",
    "show_device_info",
    "show_downloaded_models",
    "show_sessions",
    "show_help",
    "show_ollama_chat",
    "main",
]


def _handle_cli_command(argv: list[str]) -> bool:
    """Handle one-shot CLI subcommands; return True if handled (process exits)."""
    if len(argv) <= 1:
        return False

    cmd = argv[1].lower()
    if cmd == "update":
        from updater import run_self_update

        result = run_self_update(VERSION)
        print("")
        sys.exit(0 if result in ("updated", "current") else 1)

    if cmd in ("--version", "-v", "version"):
        print(f"llamdrop v{VERSION}")
        sys.exit(0)

    if cmd in ("doctor", "check"):
        from doctor import cleanup_partial_downloads, run_doctor

        if "--cleanup" in argv:
            cleanup_partial_downloads(interactive=True)
        else:
            run_doctor()
        input("  Press Enter to exit...")
        sys.exit(0)

    if cmd in ("specs", "info", "hardware"):
        print(format_device_profile(build_device_profile()))
        sys.exit(0)

    if cmd in ("--help", "-h", "help"):
        print(f"llamdrop v{VERSION}")
        print("Usage: llamdrop [command] [options]\n")
        print("Commands:")
        print("  update            — update llamdrop to the latest version")
        print("  doctor            — check your install for issues")
        print("  doctor --cleanup  — scan and remove partial model downloads")
        print("  specs             — show detected device hardware profile and tier")
        print("  version           — show current version\n")
        print("Run without arguments to open the interactive menu.")
        sys.exit(0)

    return False


def _run_first_launch_briefing(device_profile) -> None:
    """Show the one-time hardware welcome card on first launch."""
    first_run_flag = os.path.expanduser("~/.llamdrop/.welcomed")
    if os.path.exists(first_run_flag):
        return

    os.system("clear")
    print_banner(VERSION)

    if hasattr(device_profile, "tier"):
        device_class = device_profile.tier
        rec: dict = {}
        cpu_name = device_profile.cpu_model
        threads = device_profile.threads
        ctx = device_profile.ctx_size
        ram_avail = device_profile.ram_effective_gb
    else:
        device_class = device_profile.get("device_class", "low")
        rec = device_profile.get("recommendation", {})
        cpu_name = device_profile["cpu"].get("chip", "Unknown")
        threads = device_profile["optimal_threads"]
        ctx = device_profile["safe_context"]
        ram_avail = device_profile["ram"].get("effective_avail_gb", 0)

    print(c(BOLD, "  👋 Welcome to llamdrop!\n"))

    shown_rich = False
    if _SPECS_OK:
        try:
            backend = dynamic_probe_backend(device_profile)
            if backend == "vulkan":
                device_profile.gpu_layers = 999
                device_profile.gpu_usable = True
            elif backend == "cpu":
                device_profile.gpu_layers = 0
                device_profile.gpu_usable = False

            print(c(CYAN, "  Analysing your hardware...\n"))
            for line in format_device_profile(device_profile).splitlines():
                print("  " + line if not line.startswith("  ") else line)
            for line in format_model_recommendations(device_profile).splitlines():
                if line.strip().startswith("★"):
                    print(c(GREEN, line))
                elif line.strip().startswith("⚠"):
                    print(c(YELLOW, line))
                else:
                    print(line)
            print("  llamdrop has auto-configured itself for your hardware.")
            print("  Go to Browse & Download to grab your first model.\n")
            input("  Press Enter to continue...")
            shown_rich = True
        except (AttributeError, OSError, ValueError) as exc:
            _log.warning("Rich welcome briefing failed, falling back: %s", exc)

    if not shown_rich:
        dynamic_probe_backend(device_profile)
        print(c(CYAN, "  Detected your device:\n"))
        print(f"   Chip     : {cpu_name}")
        print(f"   RAM      : {ram_avail}GB effective")
        print(f"   Class    : {device_class}")
        print(f"   Threads  : {threads} performance cores")
        print(f"   Context  : {ctx} tokens\n")
        suggested = rec.get("suggested_models", [])
        if suggested:
            print(c(GREEN, f"   Start with: {', '.join(suggested)}"))
        print("\n  llamdrop has auto-configured itself for your hardware.\n")
        input("  Press Enter to continue...")

    try:
        with open(first_run_flag, "w", encoding="utf-8") as f:
            f.write("ok")
    except OSError as exc:
        _log.debug("Could not write first-run flag %s: %s", first_run_flag, exc)


def _resolve_vulkan_info(device_profile) -> dict:
    """Resolve GPU/Vulkan status from DeviceProfile or fallback detector."""
    print("  Checking GPU acceleration...", end="", flush=True)
    if _SPECS_OK:
        try:
            if device_profile.gpu_usable:
                print(c(GREEN, f" ✓ {device_profile.gpu_model}"))
                return {
                    "available": True,
                    "gpu_type": device_profile.gpu_model,
                    "note": device_profile.gpu_note,
                }
            gpu_note = device_profile.gpu_note or "CPU only"
            print(" CPU only")
            if device_profile.gpu_vendor not in ("none",):
                print(c(YELLOW, f"  Note: {gpu_note}"))
            return {
                "available": False,
                "gpu_type": device_profile.gpu_model,
                "note": gpu_note,
            }
        except AttributeError:
            pass

    vulkan_info = detect_vulkan()
    if vulkan_info.get("available"):
        print(c(GREEN, f" ✓ {vulkan_info['gpu_type']}"))
    else:
        print(" CPU only")
    return vulkan_info


def _resolve_models_json_path() -> str:
    """Return the freshest models.json path between user data and bundled copy."""
    user_path = os.path.expanduser("~/.llamdrop/models.json")
    bundled_path = os.path.join(SCRIPT_DIR, "models.json")
    if os.path.exists(user_path) and os.path.exists(bundled_path):
        if os.path.getmtime(bundled_path) > os.path.getmtime(user_path):
            return bundled_path
        return user_path
    if os.path.exists(user_path):
        return user_path
    if os.path.exists(bundled_path):
        return bundled_path
    return user_path


def _launch_local_model_chat(model_info: dict, device_profile, models_json: str, default_variant: str) -> None:
    """Launch a selected local GGUF model with optional file context."""
    os.system("clear")
    print_banner(VERSION)
    cmd, v_info, status = launch_model(model_info["path"], device_profile)
    if cmd is None:
        print(c(RED, f"\n  Error: {status}"))
        input(f"\n  {t('press_enter_back')}")
        return

    v_key = model_info.get("_best_variant_key", default_variant)
    print(c(BOLD, "  Launch settings:\n"))
    internal = os.path.realpath(os.path.expanduser("~/.llamdrop/models"))
    mmap_on = os.path.realpath(model_info["path"]).startswith(internal)
    print(get_launch_summary(device_profile, model_info["filename"], v_key, v_info, 0, mmap_active=mmap_on))

    ctx_size = getattr(device_profile, "ctx_size", None) or (
        device_profile.get("safe_context", 2048) if hasattr(device_profile, "get") else 2048
    )
    file_content, file_path = prompt_for_file(ctx_size)
    input("\n  Press Enter to start chatting...")
    fmt = model_info.get("prompt_format") or _lookup_prompt_format(models_json, model_info["filename"])
    run_chat(
        cmd,
        model_info["filename"],
        device_profile,
        model_path=model_info["path"],
        prompt_format=fmt,
        file_context=file_content,
        file_context_name=file_path,
    )


def _download_selected_model(selected_model: dict, device_profile, unverified: bool = False) -> None:
    """Handle variant check and download flow for a selected catalog/HF model."""
    os.system("clear")
    print_banner(VERSION)
    if unverified:
        print(c(YELLOW, f"  {t('unverified_warn')}\n"))

    _v_key, variant = smart_pick_variant(selected_model)
    filename = variant.get("filename", "") if variant else ""
    if filename and model_is_downloaded(filename):
        print(c(GREEN, f"  ✓ {t('already_dl')}"))
        input(f"\n  {t('press_enter_back')}")
        return

    success, _path, msg = download_model(selected_model, device_profile)
    if success:
        print(c(GREEN, f"\n  ✓ {t('dl_ready')}"))
    else:
        print(c(RED, f"\n  {t('dl_failed')}: {msg}"))
    input(f"\n  {t('press_enter_back')}")


def _menu_index(menu_items: list, icon: str, fallback: int = -1) -> int:
    """Return the menu row index matching a given icon, or fallback."""
    target = icon.strip()
    for i, (ic, _label, _desc) in enumerate(menu_items):
        if ic.strip() == target:
            return i
    return fallback


def main() -> None:
    """Main CLI and interactive TUI entry point."""
    _handle_cli_command(sys.argv)

    load_language()
    print(f"  {t('loading')}")
    device_profile = get_device_profile()

    if _SPECS_OK:
        try:
            device_profile = build_device_profile()
        except (OSError, ValueError, RuntimeError) as exc:
            _log.warning("build_device_profile failed, using legacy profile: %s", exc)

    apply_to_device_profile(device_profile)
    create_default_config()

    _run_first_launch_briefing(device_profile)
    vulkan_info = _resolve_vulkan_info(device_profile)
    models_json = _resolve_models_json_path()

    run_background_update(VERSION)
    version_notice = get_pending_version_notice()

    while True:
        choice = curses.wrapper(run_main_menu, device_profile, version_notice, vulkan_info)
        version_notice = None

        menu_items = get_menu_items(device_profile)

        idx_chat = _menu_index(menu_items, "🚀")
        idx_browse = _menu_index(menu_items, "⬇️")
        idx_search = _menu_index(menu_items, "🔎")
        idx_mymodels = _menu_index(menu_items, "📂")
        idx_resume = _menu_index(menu_items, "💾")
        idx_ollama = _menu_index(menu_items, "🤖")
        idx_device = _menu_index(menu_items, "🔧")
        idx_doctor = _menu_index(menu_items, "🩺")
        idx_config = _menu_index(menu_items, "⚙️")
        idx_update = _menu_index(menu_items, "🆙")
        idx_engine = _menu_index(menu_items, "⚡")
        idx_lang = _menu_index(menu_items, "🌐")
        idx_help = _menu_index(menu_items, "❓")
        idx_quit = _menu_index(menu_items, "✕")

        if choice == idx_chat:
            model_info = show_downloaded_models(device_profile, VERSION)
            if model_info:
                _launch_local_model_chat(model_info, device_profile, models_json, "downloaded")
        elif choice == idx_browse:
            selected_model, status = show_browser(device_profile, models_json)
            if selected_model and status == "ok":
                _download_selected_model(selected_model, device_profile, unverified=False)
        elif choice == idx_search:
            selected_model = show_hf_search(device_profile, VERSION)
            if selected_model:
                _download_selected_model(selected_model, device_profile, unverified=True)
        elif choice == idx_mymodels:
            model_info = show_downloaded_models(device_profile, VERSION)
            if model_info:
                _launch_local_model_chat(model_info, device_profile, models_json, "local")
        elif choice == idx_resume:
            model_name, history = show_sessions(VERSION)
            if model_name and history:
                model_path = None
                seen = set()
                for m in get_downloaded_models() + get_all_gguf_files():
                    p = m["path"]
                    if p in seen:
                        continue
                    seen.add(p)
                    if (
                        model_name.lower() == m["filename"].lower()
                        or model_name.lower() in m["filename"].lower()
                        or m["filename"].lower() in model_name.lower()
                    ):
                        model_path = p
                        break

                if model_path:
                    os.system("clear")
                    print_banner(VERSION)
                    print(c(BOLD, f"  Resuming: {model_name}"))
                    print(c(CYAN, f"  History : {len(history)} messages loaded\n"))
                    cmd, _v_info, status = launch_model(model_path, device_profile)
                    if cmd:
                        input("  Press Enter to continue chatting...")
                        run_chat(cmd, model_name, device_profile, initial_history=history, model_path=model_path)
                    else:
                        print(c(RED, f"\n  Could not launch: {status}"))
                        input(f"\n  {t('press_enter_back')}")
                else:
                    print(c(YELLOW, f"\n  Model file for '{model_name}' not found."))
                    print("  Go to 'Browse & download' to re-download it.")
                    input(f"\n  {t('press_enter_back')}")
        elif choice == idx_ollama and idx_ollama >= 0:
            show_ollama_chat(device_profile, VERSION)
        elif choice == idx_device:
            show_device_info(device_profile, vulkan_info, VERSION)
        elif choice == idx_doctor:
            os.system("clear")
            from doctor import run_doctor

            run_doctor()
            input(f"  {t('press_enter_back')}")
        elif choice == idx_config:
            os.system("clear")
            print_banner(VERSION)
            show_config()
        elif choice == idx_update:
            os.system("clear")
            print_banner(VERSION)
            print(c(BOLD, "  Update llamdrop App\n"))
            from updater import run_self_update

            run_self_update(VERSION, verbose=True)
            input(f"\n  {t('press_enter_back')}")
        elif choice == idx_engine:
            os.system("clear")
            print_banner(VERSION)
            from updater import run_engine_update

            run_engine_update(verbose=True)
            input(f"\n  {t('press_enter_back')}")
        elif choice == idx_lang:
            os.system("clear")
            print_banner(VERSION)
            choose_language_menu()
            load_language()
        elif choice == idx_help:
            show_help(VERSION)
        elif choice == idx_quit:
            os.system("clear")
            print(c(BLUE + BOLD, "\n  🦙 llamdrop"))
            print(c(CYAN, f"  {t('goodbye')}"))
            print(c(YELLOW, "  Star the repo: github.com/DeVenLucaz/llamdrop"))
            print("")
            sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(c(CYAN, f"\n\n  {t('goodbye')} 🦙\n"))
        sys.exit(0)
