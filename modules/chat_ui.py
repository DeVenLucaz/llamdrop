"""
llamdrop - chat_ui.py
Chat terminal header, help text, markdown export, and exit save prompt.
"""

from __future__ import annotations

import os
import re
import time

try:
    from logger import get_logger
except ImportError:
    from modules.logger import get_logger

_log = get_logger(__name__)


def _export_chat(history: list[dict], model_name: str) -> None:
    """Export conversation to a markdown file in Downloads."""
    if not history:
        print("  Nothing to export yet.")
        return

    export_dirs = [
        os.path.expanduser("~/storage/shared/Download"),
        os.path.expanduser("~/storage/downloads"),
        os.path.expanduser("~/Downloads"),
        os.path.expanduser("~/.llamdrop/exports"),
    ]
    export_dir = next((d for d in export_dirs if os.path.isdir(d)), None)
    if not export_dir:
        export_dir = os.path.expanduser("~/.llamdrop/exports")
        os.makedirs(export_dir, exist_ok=True)

    timestamp = time.strftime("%Y%m%d_%H%M%S")
    safe_model = re.sub(r"[^a-zA-Z0-9.\-]", "-", model_name)[:30].strip("-").lower()
    filepath = os.path.join(export_dir, f"llamdrop-{safe_model}-{timestamp}.md")

    lines = [
        "# llamdrop Chat Export",
        "",
        f"**Model:** {model_name}",
        f"**Date:** {time.strftime('%Y-%m-%d %H:%M')}",
        f"**Messages:** {len(history)}",
        "",
        "---",
        "",
    ]
    for turn in history:
        role = turn.get("role", "user").capitalize()
        content = turn.get("content", "")
        if content in ("[response above]", "I responded above."):
            continue
        lines.append(f"**{role}:** {content}")
        lines.append("")

    try:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        print(f"  ✓ Exported to: {filepath}")
    except OSError as exc:
        _log.warning("Export failed for %s: %s", filepath, exc)
        print(f"  ✗ Export failed: {exc}")


def _print_chat_header(model_name: str, device_profile, file_context_name: str | None = None) -> None:
    """Print chat banner with model name, free RAM, context window, and focused file."""
    if hasattr(device_profile, "ram_avail_gb"):
        avail = device_profile.ram_avail_gb
        ctx = device_profile.ctx_size
    else:
        ram = device_profile["ram"]
        avail = ram.get("available_gb", 0)
        ctx = device_profile.get("safe_context", 1024)
    print("\n")
    print("  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f"  🦙 Chat · {model_name}")
    print(f"  RAM: {avail}GB free · Context: {ctx} tokens")
    if file_context_name:
        print(f"  📎 Focused mode · {os.path.basename(file_context_name)}")
    print("  Type /help for commands · Ctrl+C or /quit to exit")
    print("  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")


def _print_chat_help() -> None:
    """Print available interactive chat slash commands."""
    print("\n  Chat commands:")
    print("  /save   — save this conversation")
    print("  /export — export chat to markdown file in Downloads")
    print("  /clear  — clear all conversation history")
    print("  /trim   — manually trim old context to free RAM")
    print("  /ram    — show current RAM usage")
    print("  /quit   — exit chat")
    print("")


def _handle_exit(history: list[dict], model_name: str, session_name: str, save_fn) -> None:
    """Prompt to save non-empty chat history before exiting."""
    if not history:
        print("  Goodbye!")
        return
    try:
        print("\n  Save this conversation? (y/N): ", end="")
        if input().strip().lower() == "y":
            path = save_fn(session_name, model_name, history)
            print(f"  ✓ Saved: {path}")
    except (EOFError, KeyboardInterrupt, OSError):
        pass
    print("  Goodbye! 🦙")
