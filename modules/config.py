"""
llamdrop - config.py
User configuration file support (~/.llamdrop/config.json).
"""

from __future__ import annotations

import json
import os
import time
from typing import Any

try:
    from logger import get_logger
except ImportError:
    from modules.logger import get_logger

_log = get_logger(__name__)

LLAMDROP_DIR = os.path.expanduser("~/.llamdrop")
CONFIG_FILE = os.path.join(LLAMDROP_DIR, "config.json")

CONFIG_SCHEMA: dict[str, dict[str, Any]] = {
    "threads": {"type": int, "default": None, "min": 1, "max": 32},
    "context_size": {"type": int, "default": None, "min": 128, "max": 8192},
    "batch_size": {"type": int, "default": None, "min": 32, "max": 2048},
    "max_tokens": {"type": int, "default": 512, "min": 50, "max": 2048},
    "temperature": {"type": float, "default": 0.7, "min": 0.0, "max": 2.0},
    "system_prompt": {"type": str, "default": None},
    "auto_save_sessions": {"type": bool, "default": True},
    "warn_battery_below": {"type": int, "default": 15, "min": 0, "max": 100},
    "backend": {"type": str, "default": "auto"},
    "allow_thermal_melt": {"type": bool, "default": False},
}

DEFAULT_SYSTEM_PROMPT = (
    "You are a helpful AI assistant. "
    "Be concise and clear. If you don't know something, say so."
)

_DESCRIPTIONS = {
    "threads": "CPU threads to use during inference (1–32)",
    "context_size": "Context window size in tokens (128–8192)",
    "batch_size": "Batch size for prompt processing (32–2048)",
    "max_tokens": "Max tokens per model response (50–2048)",
    "temperature": "Sampling temperature — 0.0=focused, 2.0=creative (0.0–2.0)",
    "system_prompt": "Custom system prompt (overrides default)",
    "auto_save_sessions": "Auto-save conversations (true/false)",
    "warn_battery_below": "Warn before chat if battery is below this % (0–100)",
}

_config_cache: dict[str, Any] | None = None
_config_mtime: float | None = None


def _read_raw_user_config() -> dict:
    """Read raw user JSON dict from CONFIG_FILE, returning {} on missing/corrupt file."""
    if not os.path.exists(CONFIG_FILE):
        return {}
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError) as exc:
        _log.warning("Failed to read config %s: %s", CONFIG_FILE, exc)
        return {}


def load_config(force: bool = False) -> dict:
    """Load config from ~/.llamdrop/config.json, caching by mtime."""
    global _config_cache, _config_mtime

    current_mtime: float | None = None
    if os.path.exists(CONFIG_FILE):
        try:
            current_mtime = os.path.getmtime(CONFIG_FILE)
        except OSError as exc:
            _log.debug("Could not stat config %s: %s", CONFIG_FILE, exc)

    if _config_cache is not None and not force and current_mtime == _config_mtime:
        return _config_cache

    user_config = _read_raw_user_config()
    config: dict[str, Any] = {}
    for key, schema in CONFIG_SCHEMA.items():
        val = user_config.get(key)
        if val is None:
            config[key] = schema["default"]
            continue

        val_type: Any = schema["type"]
        try:
            val = val_type(val)
        except (ValueError, TypeError):
            _log.warning("Invalid config value for %s (%r); using default", key, val)
            config[key] = schema["default"]
            continue

        min_val: Any = schema.get("min")
        max_val: Any = schema.get("max")
        if min_val is not None and val < min_val:
            val = min_val
        if max_val is not None and val > max_val:
            val = max_val
        config[key] = val

    _config_cache = config
    _config_mtime = current_mtime
    return config


def get(key: str, fallback=None):
    """Get a single config value."""
    return load_config().get(key, fallback)


def save_config(updates: dict) -> None:
    """Merge updates into ~/.llamdrop/config.json and invalidate cache."""
    global _config_cache, _config_mtime
    existing = _read_raw_user_config()
    existing.update(updates)

    os.makedirs(LLAMDROP_DIR, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(existing, f, indent=2)

    _config_cache = None
    _config_mtime = None


def create_default_config() -> None:
    """Write a default config.json and README on first install or reset."""
    os.makedirs(LLAMDROP_DIR, exist_ok=True)
    if not os.path.exists(CONFIG_FILE):
        default = {
            "max_tokens": 512,
            "temperature": 0.7,
            "auto_save_sessions": True,
            "warn_battery_below": 15,
        }
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(default, f, indent=2)

        readme = CONFIG_FILE.replace(".json", "_README.txt")
        try:
            with open(readme, "w", encoding="utf-8") as f:
                f.write(
                    "llamdrop config.json — edit this file to override auto-detected settings.\n"
                    "Delete any key to let llamdrop auto-detect it again.\n\n"
                    "Available keys:\n"
                    "  threads            — CPU thread count (int, 1–32)\n"
                    "  context_size       — context window in tokens (int, 128–8192)\n"
                    "  batch_size         — batch size (int, 32–2048)\n"
                    "  max_tokens         — max tokens per response (int, 50–2048)\n"
                    "  temperature        — sampling temperature (float, 0.0–2.0)\n"
                    "  system_prompt      — custom system prompt (string)\n"
                    "  auto_save_sessions — auto-save conversations (bool)\n"
                    "  warn_battery_below — warn if battery % below this (int, 0–100)\n"
                )
        except OSError as exc:
            _log.debug("Could not write config README %s: %s", readme, exc)


def apply_to_device_profile(device_profile):
    """Override device_profile values with user config where set."""
    config = load_config()

    if hasattr(device_profile, "threads"):
        if config.get("threads") is not None:
            device_profile.threads = config["threads"]
        if config.get("context_size") is not None:
            device_profile.ctx_size = config["context_size"]
        if config.get("batch_size") is not None:
            device_profile.batch_size = config["batch_size"]

        backend = config.get("backend", "auto")
        if backend == "cpu":
            device_profile.gpu_layers = 0
            device_profile.gpu_usable = False
        elif backend == "vulkan":
            device_profile.gpu_layers = 999
            device_profile.gpu_usable = True
    else:
        if config.get("threads") is not None:
            device_profile["optimal_threads"] = config["threads"]
        if config.get("context_size") is not None:
            device_profile["safe_context"] = config["context_size"]
        if config.get("batch_size") is not None:
            device_profile["safe_batch"] = config["batch_size"]

    return device_profile


def get_system_prompt() -> str:
    """Return user's custom system prompt or the default."""
    custom = get("system_prompt")
    return custom if custom else DEFAULT_SYSTEM_PROMPT


def get_max_tokens() -> int:
    return get("max_tokens", 512)


def get_temperature() -> float:
    return get("temperature", 0.7)


def _edit_config_key(key: str, colors: dict[str, str]) -> None:
    """Prompt user to update or reset a single config key."""
    global _config_cache, _config_mtime
    green, red, bold, reset = colors["GREEN"], colors["RED"], colors["BOLD"], colors["RESET"]

    schema = CONFIG_SCHEMA[key]
    current = load_config().get(key)
    desc = _DESCRIPTIONS.get(key, "")

    print(f"\n  {bold}{key}{reset}")
    print(f"  {desc}")
    print(f"  Current value : {current if current is not None else 'auto-detected'}")
    if "min" in schema and "max" in schema:
        print(f"  Range         : {schema['min']} – {schema['max']}")
    if schema["type"] is bool:
        print("  Values        : true / false")
    print("  (Press Enter to keep current, type 'auto' to remove override)\n")

    try:
        if key == "system_prompt":
            if current:
                print("  Current prompt:")
                for line in str(current).splitlines():
                    print(f"    {line}")
            print("\n  Enter new prompt (single line, or press Enter to keep):")
            new_val_raw = input("  > ").strip()
        else:
            new_val_raw = input("  New value: ").strip()
    except (EOFError, KeyboardInterrupt):
        return

    if not new_val_raw:
        return

    if new_val_raw.lower() == "auto":
        if os.path.exists(CONFIG_FILE):
            try:
                existing = _read_raw_user_config()
                existing.pop(key, None)
                with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                    json.dump(existing, f, indent=2)
                _config_cache = None
                _config_mtime = None
                print(f"  {green}✓ '{key}' removed — will be auto-detected.{reset}")
            except OSError as exc:
                print(f"  {red}✗ Could not update config: {exc}{reset}")
        time.sleep(1)
        return

    try:
        new_val: Any
        if schema["type"] is bool:
            low = new_val_raw.lower()
            if low in ("true", "yes", "1"):
                new_val = True
            elif low in ("false", "no", "0"):
                new_val = False
            else:
                raise ValueError("Expected true or false")
        else:
            val_type: Any = schema["type"]
            new_val = val_type(new_val_raw)
    except (ValueError, TypeError) as exc:
        print(f"  {red}✗ Invalid value: {exc}{reset}")
        time.sleep(1.2)
        return

    min_val: Any = schema.get("min")
    max_val: Any = schema.get("max")
    if min_val is not None and new_val < min_val:
        print(f"  {red}✗ Too low — minimum is {min_val}{reset}")
        time.sleep(1.2)
        return
    if max_val is not None and new_val > max_val:
        print(f"  {red}✗ Too high — maximum is {max_val}{reset}")
        time.sleep(1.2)
        return

    save_config({key: new_val})
    print(f"  {green}✓ Saved: {key} = {new_val}{reset}")
    time.sleep(0.8)


def show_config() -> None:
    """Interactive config viewer and editor."""
    global _config_cache, _config_mtime
    colors = {
        "GREEN": "\033[32m",
        "YELLOW": "\033[33m",
        "CYAN": "\033[36m",
        "BOLD": "\033[1m",
        "RESET": "\033[0m",
        "RED": "\033[31m",
    }
    green, yellow, cyan = colors["GREEN"], colors["YELLOW"], colors["CYAN"]
    bold, reset, red = colors["BOLD"], colors["RESET"], colors["RED"]

    while True:
        os.system("clear")
        config = load_config()
        user_config = _read_raw_user_config()

        print(f"\n  {bold}llamdrop — Settings{reset}  ({CONFIG_FILE})\n")
        keys = [k for k in CONFIG_SCHEMA if not k.startswith("_")]
        for idx, key in enumerate(keys, 1):
            val = config.get(key)
            source = f"{green}(saved){reset}" if key in user_config else f"{yellow}(auto) {reset}"
            display = str(val) if val is not None else "auto-detected"
            if key == "system_prompt" and val and len(str(val)) > 40:
                display = str(val)[:40] + "..."
            print(f"  {cyan}{idx}.{reset} {key:<22} {display:<44} {source}")

        print(
            f"\n  {bold}[E]{reset} Edit a setting   "
            f"{bold}[R]{reset} Reset all to defaults   "
            f"{bold}[B]{reset} Back\n"
        )

        try:
            choice = input("  > ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return

        if choice in ("b", "back", ""):
            return

        if choice == "r":
            try:
                confirm = input("\n  Reset ALL settings to defaults? (y/N): ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                continue
            if confirm == "y":
                try:
                    if os.path.exists(CONFIG_FILE):
                        os.remove(CONFIG_FILE)
                except OSError as exc:
                    _log.warning("Could not remove %s: %s", CONFIG_FILE, exc)
                _config_cache = None
                _config_mtime = None
                create_default_config()
                print(f"  {green}✓ Config reset to defaults.{reset}")
                time.sleep(1)
            continue

        if choice == "e":
            try:
                idx = int(input(f"\n  Enter setting number to edit (1–{len(keys)}): ").strip()) - 1
                if not (0 <= idx < len(keys)):
                    raise ValueError
            except (ValueError, EOFError, KeyboardInterrupt):
                print(f"  {red}Invalid selection.{reset}")
                time.sleep(0.8)
                continue
            _edit_config_key(keys[idx], colors)
            continue

        try:
            idx = int(choice) - 1
            if 0 <= idx < len(keys):
                _edit_config_key(keys[idx], colors)
        except ValueError:
            continue
