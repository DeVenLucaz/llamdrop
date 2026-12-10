"""
llamdrop - chat.py
Conversation session management, RAM-aware context trimming, and chat loop.
"""

from __future__ import annotations

import json
import os
import time

try:
    from chat_ui import (
        _export_chat,
        _handle_exit as _chat_handle_exit,
        _print_chat_header,
        _print_chat_help,
    )
    from logger import get_logger
    from validation import resolve_safe_path, validate_session_name
    from inference import (
        BIN_DIR,
        ThinkingIndicator,
        _InferenceRamWatcher,
        _clean_memory,
        _dispatch_inference,
        _get_env,
        _launch_llama,
        _run_inference,
        get_available_ram_gb,
    )
    from prompts import (
        _build_assistant_turn,
        _build_prompt,
        _build_turn,
        _extract_response,
        _print_response,
    )
except ImportError:
    from modules.chat_ui import (
        _export_chat,
        _handle_exit as _chat_handle_exit,
        _print_chat_header,
        _print_chat_help,
    )
    from modules.logger import get_logger
    from modules.validation import resolve_safe_path, validate_session_name
    from modules.inference import (
        BIN_DIR,
        ThinkingIndicator,
        _InferenceRamWatcher,
        _clean_memory,
        _dispatch_inference,
        _get_env,
        _launch_llama,
        _run_inference,
        get_available_ram_gb,
    )
    from modules.prompts import (
        _build_assistant_turn,
        _build_prompt,
        _build_turn,
        _extract_response,
        _print_response,
    )

try:
    from benchmarks import parse_tps_from_output, record_benchmark
except ImportError:
    def record_benchmark(*a, **k):
        pass

    def parse_tps_from_output(t):
        return 0.0, 0.0

try:
    from config import get, get_max_tokens, get_system_prompt, get_temperature
except ImportError:
    def get_system_prompt():
        return "You are a helpful AI assistant. Be concise and clear."

    def get_max_tokens():
        return 300

    def get_temperature():
        return 0.7

    def get(key, fallback=None):
        return fallback

try:
    from battery import InferenceBatteryTracker, check_battery_before_chat
    BATTERY_AVAILABLE = True
except ImportError:
    BATTERY_AVAILABLE = False

    class InferenceBatteryTracker:
        def start(self):
            pass

        def stop(self):
            pass

        def format_drop(self):
            return ""

_log = get_logger(__name__)

SESSIONS_DIR = os.path.expanduser("~/.llamdrop/sessions")

__all__ = [
    "SESSIONS_DIR",
    "BIN_DIR",
    "get_sessions_dir",
    "list_sessions",
    "save_session",
    "load_session",
    "ram_status_line",
    "trim_history",
    "should_trim",
    "run_chat",
    "ThinkingIndicator",
    "_InferenceRamWatcher",
    "_build_prompt",
    "_build_turn",
    "_build_assistant_turn",
    "_extract_response",
    "_print_response",
    "_run_inference",
    "_dispatch_inference",
    "_launch_llama",
    "_clean_memory",
    "_get_env",
]


def get_sessions_dir() -> str:
    """Return ~/.llamdrop/sessions, creating it if needed."""
    os.makedirs(SESSIONS_DIR, exist_ok=True)
    return SESSIONS_DIR


def list_sessions() -> list[dict]:
    """List saved chat sessions sorted newest-first."""
    d = get_sessions_dir()
    sessions: list[dict] = []
    try:
        for fname in sorted(os.listdir(d), reverse=True):
            if not fname.endswith(".json"):
                continue
            path = os.path.join(d, fname)
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                sessions.append({
                    "file": fname,
                    "path": path,
                    "model": data.get("model_name", "Unknown"),
                    "turns": len(data.get("history", [])),
                    "saved_at": data.get("saved_at", ""),
                })
            except (OSError, json.JSONDecodeError, AttributeError) as exc:
                _log.warning("Skipping invalid session file %s: %s", path, exc)
    except OSError as exc:
        _log.warning("Could not list sessions directory %s: %s", d, exc)
    return sessions


def save_session(session_name: str, model_name: str, history: list[dict]) -> str:
    """Save chat history to a validated JSON file in SESSIONS_DIR."""
    d = get_sessions_dir()
    safe_name = validate_session_name(session_name)
    path = resolve_safe_path(d, f"{safe_name}.json")
    data = {
        "model_name": model_name,
        "saved_at": time.strftime("%Y-%m-%d %H:%M"),
        "history": history,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return path


def load_session(path: str):
    """Load (model_name, history) from a saved session JSON file."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data.get("model_name", ""), data.get("history", [])
    except (OSError, json.JSONDecodeError, AttributeError) as exc:
        _log.warning("Could not load session %s: %s", path, exc)
        return None, []


def ram_status_line(avail_gb: float | None = None) -> str:
    """Return a colour-coded RAM status string."""
    avail = avail_gb if avail_gb is not None else get_available_ram_gb()
    if avail < 0.8:
        icon, warn = "🔴", " ⚠ CRITICAL"
    elif avail < 1.5:
        icon, warn = "🟡", " ⚠ LOW"
    else:
        icon, warn = "🟢", ""
    return f"{icon} RAM: {avail}GB free{warn}"


def trim_history(history: list[dict], keep_turns: int = 4) -> tuple[list[dict], int]:
    """Preserve the opening exchange (first 2 entries) and most recent tail turns."""
    keep_turns = max(2, keep_turns)
    if len(history) <= keep_turns:
        return history, 0

    anchor = 2
    tail_keep = max(keep_turns - anchor, 0)
    if tail_keep == 0:
        return history[:anchor], len(history) - anchor

    if len(history) <= anchor + tail_keep:
        return history, 0

    trimmed_count = len(history) - anchor - tail_keep
    return history[:anchor] + history[-tail_keep:], trimmed_count


def should_trim(avail_ram_gb: float, warn_threshold: float = 1.5, critical_threshold: float = 0.8):
    """Return 'critical', 'warn', or None based on available RAM."""
    if avail_ram_gb < critical_threshold:
        return "critical"
    if avail_ram_gb < warn_threshold:
        return "warn"
    return None


def run_chat(
    cmd,
    model_name: str,
    device_profile,
    model_path: str | None = None,
    prompt_format: str = "chatml",
    initial_history=None,
    session_name: str | None = None,
    ollama_model: str | None = None,
    file_context: str | None = None,
    file_context_name: str | None = None,
) -> None:
    """Manage the interactive chat session loop."""
    history = initial_history or []
    system_prompt = get_system_prompt()

    if file_context and file_context_name:
        try:
            from filecontext import build_file_system_prompt

            system_prompt = build_file_system_prompt(system_prompt, file_context, file_context_name)
        except ImportError:
            pass

    max_tokens = get_max_tokens()
    temperature = get_temperature()

    if BATTERY_AVAILABLE:
        try:
            from config import load_config

            melt_allowed = load_config().get("allow_thermal_melt", False)
        except ImportError:
            melt_allowed = False

        if not melt_allowed:
            warn_below = get("warn_battery_below", 15)
            ok, msg = check_battery_before_chat(warn_below)
            if not ok:
                print(f"\n  {msg}\n")
                try:
                    if input("  Continue anyway? (y/N): ").strip().lower() != "y":
                        return
                except (EOFError, KeyboardInterrupt):
                    return

    _print_chat_header(model_name, device_profile, file_context_name=file_context_name)

    if not session_name:
        session_name = f"session_{time.strftime('%Y%m%d_%H%M%S')}"

    watcher = _InferenceRamWatcher()
    autosave_every_turns = 10
    last_save_len = 0
    indicator = ThinkingIndicator()

    prompt_buffer = None
    prompt_buf_format = None

    try:
        while True:
            avail_now = get_available_ram_gb()
            print(f"\n  {ram_status_line(avail_now)}\n")

            try:
                user_input = input("  You: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n")
                _handle_exit(history, model_name, session_name)
                break

            if not user_input:
                continue

            lowered = user_input.lower()
            if lowered in ("/quit", "/exit", "/q"):
                _handle_exit(history, model_name, session_name)
                break
            if lowered == "/save":
                path = save_session(session_name, model_name, history)
                print(f"  ✓ Session saved: {path}")
                continue
            if lowered == "/clear":
                history = []
                last_save_len = 0
                save_session(session_name, model_name, history)
                print("  ✓ Conversation cleared")
                continue
            if lowered == "/export":
                _export_chat(history, model_name)
                continue
            if lowered == "/trim":
                history, n = trim_history(history, keep_turns=4)
                prompt_buffer = None
                print(f"  ✓ Trimmed {n} old messages (kept {len(history)})")
                continue
            if lowered == "/help":
                _print_chat_help()
                continue
            if lowered == "/ram":
                print(f"  {ram_status_line(get_available_ram_gb())}")
                continue

            trim_level = should_trim(avail_now)
            if trim_level == "critical":
                print("  🔴 CRITICAL RAM — auto-trimming context to 2 turns...")
                history, n = trim_history(history, keep_turns=2)
                if n:
                    print(f"  ✓ Trimmed {n} old messages")
                prompt_buffer = None
            elif trim_level == "warn":
                print("  🟡 LOW RAM — auto-trimming context to 4 turns...")
                history, n = trim_history(history, keep_turns=4)
                if n:
                    print(f"  ✓ Trimmed {n} old messages")
                prompt_buffer = None

            history.append({"role": "user", "content": user_input})

            if prompt_buffer is None or prompt_buf_format != prompt_format:
                prompt = _build_prompt(history, system_prompt, prompt_format)
                prompt_buf_format = prompt_format
            else:
                prompt = prompt_buffer + _build_turn(user_input, prompt_format)
            prompt_buffer = prompt

            print("")
            bat_tracker = InferenceBatteryTracker()
            bat_tracker.start()
            watcher.start()
            indicator.start()

            result = _dispatch_inference(
                cmd,
                prompt,
                max_tokens,
                temperature,
                device_profile,
                ollama_model=ollama_model,
            )
            raw_out, clean_response, _backend_used = (
                result if result is not None else (None, "", "llama.cpp")
            )

            watcher.stop()
            bat_tracker.stop()
            indicator.stop()

            if clean_response:
                _print_response(clean_response)
            elif raw_out is None:
                print("  ⚠ Model failed to start. Check the error above.")
                print("  Tip: Run llamdrop doctor or try a smaller model.")
                continue

            bat_drop = bat_tracker.format_drop()
            if bat_drop:
                print(f"  {bat_drop}")

            if raw_out and model_path:
                gen_tps, prompt_tps = parse_tps_from_output(raw_out)
                if gen_tps > 0:
                    record_benchmark(model_path, gen_tps, prompt_tps)

            assistant_content = clean_response if clean_response else "[no response]"

            if watcher.hit_critical:
                print(f"\n  🔴 RAM hit critical during inference (min: {watcher.min_ram_gb}GB)")
                print("  Auto-trimming to 2 turns to prevent crash...")
                history.append({"role": "assistant", "content": assistant_content})
                history, _ = trim_history(history, keep_turns=2)
                prompt_buffer = None
            elif watcher.hit_warn:
                print(f"\n  🟡 RAM was low during inference (min: {watcher.min_ram_gb}GB)")
                history.append({"role": "assistant", "content": assistant_content})
                history, n = trim_history(history, keep_turns=6)
                if n:
                    print(f"  Context trimmed ({n} old messages removed)")
                prompt_buffer = None
            else:
                history.append({"role": "assistant", "content": assistant_content})
                if prompt_buffer is not None:
                    prompt_buffer = prompt_buffer + _build_assistant_turn(
                        assistant_content, prompt_format
                    )

            if len(history) - last_save_len >= autosave_every_turns:
                save_session(session_name, model_name, history)
                last_save_len = len(history)

            _clean_memory(avail_now)
    except (OSError, RuntimeError, ValueError) as exc:
        watcher.stop()
        indicator.stop()
        _log.error("Chat loop error: %s", exc)
        print(f"\n  Error: {exc}")
        _handle_exit(history, model_name, session_name)


def _handle_exit(history: list[dict], model_name: str, session_name: str) -> None:
    """Prompt to save non-empty chat history before exiting."""
    _chat_handle_exit(history, model_name, session_name, save_session)
