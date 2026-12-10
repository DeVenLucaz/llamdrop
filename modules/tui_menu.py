"""
llamdrop - tui_menu.py
Curses main menu rendering, ANSI color helpers, and banner display.
"""

from __future__ import annotations

import curses
import json
import os

try:
    from battery import get_battery_line
except ImportError:
    try:
        from modules.battery import get_battery_line
    except ImportError:
        def get_battery_line() -> str:
            return ""

try:
    from device import format_profile_summary
    from i18n import t
    from launcher import llama_is_installed
    from logger import get_logger
    from ram_monitor import read_ram_full
except ImportError:
    from modules.device import format_profile_summary
    from modules.i18n import t
    from modules.launcher import llama_is_installed
    from modules.logger import get_logger
    from modules.ram_monitor import read_ram_full

_log = get_logger(__name__)

BLUE = "\033[34m"
CYAN = "\033[36m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
BOLD = "\033[1m"
RESET = "\033[0m"


def c(color: str, text: str) -> str:
    """Wrap text with ANSI color escape sequence."""
    return f"{color}{text}{RESET}"


def _lookup_prompt_format(models_json, filename: str) -> str:
    """Look up prompt_format from a models.json path or parsed dict by matching filename."""
    data = models_json
    if isinstance(models_json, str):
        try:
            with open(models_json, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError) as exc:
            _log.debug("Could not load models.json %s: %s", models_json, exc)
            return "chatml"
    try:
        for model in data.get("models", []):
            for variant in model.get("variants", {}).values():
                if variant.get("filename", "") == filename:
                    return model.get("prompt_format", "chatml")
    except (AttributeError, TypeError) as exc:
        _log.debug("Could not look up prompt format for %s: %s", filename, exc)
    return "chatml"


def print_banner(version: str = "0.10.4") -> None:
    """Clear terminal and print the llamdrop header banner."""
    os.system("clear")
    print("")
    print(c(BLUE + BOLD, "  ██ llamdrop"))
    print(c(CYAN, f"  {t('tagline')}"))
    print(c(YELLOW, f"  v{version} · {t('free_forever')} · github.com/DeVenLucaz/llamdrop"))
    print("")
    print("  " + "━" * 54)
    print("")


def get_menu_items(device_profile=None) -> list[tuple[str, str, str]]:
    """Build ordered main menu items based on runtime backend availability."""
    items = [
        ("🚀", t("menu_chat"), t("desc_chat")),
        ("⬇️ ", t("menu_browse"), t("desc_browse")),
        ("🔎", t("menu_search"), t("desc_search")),
        ("📂", t("menu_mymodels"), t("desc_mymodels")),
        ("💾", t("menu_resume"), t("desc_resume")),
    ]
    ollama_running = False
    if device_profile is not None:
        try:
            from backends.ollama import is_ollama_running

            ollama_running = (getattr(device_profile, "backend", "") == "ollama") or is_ollama_running()
        except (ImportError, OSError) as exc:
            _log.debug("Ollama check skipped: %s", exc)
    if ollama_running:
        items.append(("🤖", "Ollama Chat", "Chat using a locally-running Ollama model"))
    items += [
        ("🔧", t("menu_device"), t("desc_device")),
        ("🩺", "Doctor", "Check your install for issues"),
        ("⚙️ ", "Config", "View and edit your settings"),
        ("🆙", "Update App", "Pull latest llamdrop version from GitHub"),
        ("⚡", "Update Engine", "Update llama.cpp backend binary"),
        ("🌐", "Language / भाषा", "Change display language"),
        ("❓", t("menu_help"), t("desc_help")),
        ("✕", t("menu_quit"), ""),
    ]
    return items


def run_main_menu(stdscr, device_profile, notice=None, vulkan_info=None) -> int:
    """Render and handle keyboard navigation for the curses main menu."""
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    stdscr.keypad(True)
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_BLACK, curses.COLOR_BLUE)
    curses.init_pair(2, curses.COLOR_CYAN, -1)
    curses.init_pair(3, curses.COLOR_GREEN, -1)
    curses.init_pair(4, curses.COLOR_YELLOW, -1)
    curses.init_pair(5, curses.COLOR_RED, -1)

    selected = 0
    menu_items = get_menu_items(device_profile)

    while True:
        stdscr.clear()
        height, width = stdscr.getmaxyx()

        title = " 🦙 llamdrop "
        stdscr.attron(curses.color_pair(1) | curses.A_BOLD)
        stdscr.addstr(0, 0, title.ljust(width)[:width])
        stdscr.attroff(curses.color_pair(1) | curses.A_BOLD)

        summary = " " + format_profile_summary(device_profile)
        stdscr.attron(curses.color_pair(2))
        stdscr.addstr(1, 0, summary[:width])
        stdscr.attroff(curses.color_pair(2))

        ram_info = read_ram_full()
        avail_gb = ram_info["avail_gb"]
        total_gb = ram_info["total_gb"]
        ram_pct = int((total_gb - avail_gb) / total_gb * 100) if total_gb > 0 else 0
        bar_w = 15
        filled = int(bar_w * ram_pct / 100)
        ram_bar = "█" * filled + "░" * (bar_w - filled)
        ram_col = 5 if avail_gb < 0.8 else (4 if avail_gb < 1.5 else 3)
        ram_line = f" RAM [{ram_bar}] {avail_gb}GB free"
        stdscr.attron(curses.color_pair(ram_col))
        stdscr.addstr(2, 0, ram_line[:width])
        stdscr.attroff(curses.color_pair(ram_col))

        bat_line = get_battery_line()
        if bat_line:
            stdscr.attron(curses.color_pair(2))
            try:
                stdscr.addstr(3, 0, f"  {bat_line}"[:width])
            except curses.error:
                pass
            stdscr.attroff(curses.color_pair(2))
            llama_row = 4
        else:
            llama_row = 3

        if llama_is_installed():
            if vulkan_info and vulkan_info.get("available"):
                status = f"  llama.cpp: ✓ ready · GPU: {vulkan_info['gpu_type']}"
            else:
                status = "  llama.cpp: ✓ ready · GPU: CPU only"
            color = 3
        else:
            status = "  llama.cpp: ✗ not installed"
            color = 4
        stdscr.attron(curses.color_pair(color))
        stdscr.addstr(llama_row, 0, status[:width])
        stdscr.attroff(curses.color_pair(color))

        notice_row = llama_row + 1
        separator_row = llama_row + 2
        menu_top_row = llama_row + 4

        if notice:
            notice_line = f"  🆕 New version available: {notice}"
            stdscr.attron(curses.color_pair(4) | curses.A_BOLD)
            stdscr.addstr(notice_row, 0, notice_line[:width])
            stdscr.attroff(curses.color_pair(4) | curses.A_BOLD)

        try:
            stdscr.addstr(separator_row, 0, "─" * width)
        except curses.error:
            pass

        for i, (icon, label, desc) in enumerate(menu_items):
            row = menu_top_row + i * 2
            if row >= height - 2:
                break
            line = f"  {icon}  {label}"
            if i == selected:
                stdscr.attron(curses.color_pair(1) | curses.A_BOLD)
                stdscr.addstr(row, 0, line.ljust(width)[:width])
                stdscr.attroff(curses.color_pair(1) | curses.A_BOLD)
            else:
                stdscr.addstr(row, 0, line[:width])
                if desc:
                    col = 32
                    if col < width - 4:
                        stdscr.attron(curses.color_pair(2))
                        try:
                            stdscr.addstr(row, col, f"· {desc}"[: width - col])
                        except curses.error:
                            pass
                        stdscr.attroff(curses.color_pair(2))

        nav = f" {t('nav_hint')} "
        stdscr.attron(curses.color_pair(1))
        try:
            stdscr.addstr(height - 1, 0, nav.ljust(width)[:width])
        except curses.error:
            pass
        stdscr.attroff(curses.color_pair(1))

        stdscr.refresh()
        key = stdscr.getch()
        if key == curses.KEY_UP and selected > 0:
            selected -= 1
        elif key == curses.KEY_DOWN and selected < len(menu_items) - 1:
            selected += 1
        elif key in (curses.KEY_ENTER, ord("\n"), ord("\r")):
            return selected
        elif key in (ord("q"), ord("Q"), 27):
            return len(menu_items) - 1
