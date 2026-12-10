"""
llamdrop - doctor.py
Diagnoses your llamdrop install and device setup.
Run via: llamdrop doctor  OR from the main menu.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from typing import Any

try:
    from doctor_checks import (
        BIN_DIR,
        BOLD,
        CYAN,
        GITHUB_CHECK,
        GREEN,
        LLAMDROP_DIR,
        MODELS_DIR,
        MODELS_JSON,
        RED,
        RESET,
        SESSIONS_DIR,
        YELLOW,
        _fail,
        _ok,
        _section,
        _warn,
        check_binary,
        check_directories,
        check_models_json,
        check_network,
        check_python,
        check_ram,
        check_storage,
        check_termux_storage,
    )
    from logger import get_logger
except ImportError:
    from modules.doctor_checks import (
        BIN_DIR,
        BOLD,
        CYAN,
        GITHUB_CHECK,
        GREEN,
        LLAMDROP_DIR,
        MODELS_DIR,
        MODELS_JSON,
        RED,
        RESET,
        SESSIONS_DIR,
        YELLOW,
        _fail,
        _ok,
        _section,
        _warn,
        check_binary,
        check_directories,
        check_models_json,
        check_network,
        check_python,
        check_ram,
        check_storage,
        check_termux_storage,
    )
    from modules.logger import get_logger

_log = get_logger(__name__)

__all__ = [
    "LLAMDROP_DIR",
    "BIN_DIR",
    "MODELS_DIR",
    "SESSIONS_DIR",
    "MODELS_JSON",
    "GITHUB_CHECK",
    "GREEN",
    "YELLOW",
    "RED",
    "CYAN",
    "BOLD",
    "RESET",
    "_ok",
    "_warn",
    "_fail",
    "_section",
    "check_binary",
    "check_ram",
    "check_storage",
    "check_directories",
    "check_models_json",
    "check_network",
    "check_python",
    "check_termux_storage",
    "check_partial_downloads",
    "check_config",
    "check_benchmarks",
    "check_ollama",
    "cleanup_partial_downloads",
    "run_doctor",
]


def check_partial_downloads() -> bool:
    """Report partial (<50 MB) GGUF files left behind in MODELS_DIR."""
    _section("Model Files")
    if not os.path.isdir(MODELS_DIR):
        print("  Models directory not found — no models downloaded yet.")
        return True

    all_gguf = [f for f in os.listdir(MODELS_DIR) if f.endswith(".gguf")]
    if not all_gguf:
        print("  No models downloaded yet.")
        return True

    min_valid = 50 * 1024 * 1024
    good: list[tuple[str, int]] = []
    partial: list[tuple[str, int]] = []
    for fname in all_gguf:
        fpath = os.path.join(MODELS_DIR, fname)
        size = os.path.getsize(fpath)
        if size < min_valid:
            partial.append((fname, size))
        else:
            good.append((fname, size))

    for fname, size in good:
        _ok(fname, f"({round(size / 1024**3, 2)} GB)")

    for fname, size in partial:
        size_mb = round(size / 1024**2, 1)
        _warn(
            f"Partial/incomplete: {fname}",
            detail=f"  Only {size_mb} MB — cancelled or interrupted download.",
            fix=f"Re-download to resume, or delete manually: rm ~/.llamdrop/models/{fname}",
        )

    return len(partial) == 0


def check_config() -> bool:
    """Validate ~/.llamdrop/config.json against CONFIG_SCHEMA."""
    _section("Config Validation")
    config_file = os.path.join(LLAMDROP_DIR, "config.json")
    if not os.path.exists(config_file):
        print("  No config.json — using all auto-detected defaults. (This is fine.)")
        return True

    try:
        with open(config_file, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        _fail("config.json is corrupted — JSON parse error", str(exc), fix=f"Delete and recreate: rm {config_file}")
        return False

    _ok("config.json is valid JSON")

    try:
        sys.path.insert(0, os.path.dirname(__file__))
        from config import CONFIG_SCHEMA
    except ImportError:
        _warn("Could not import CONFIG_SCHEMA — skipping value validation")
        return True

    issues = 0
    for key, val in raw.items():
        if key not in CONFIG_SCHEMA:
            _warn(f"Unknown key: '{key}'", fix="This key is ignored — check spelling")
            issues += 1
            continue
        schema = CONFIG_SCHEMA[key]
        try:
            coerced = schema["type"](val)
        except (ValueError, TypeError):
            _fail(
                f"'{key}' has wrong type — expected {schema['type'].__name__}",
                fix=f"Fix or remove this key in {config_file}",
            )
            issues += 1
            continue
        if "min" in schema and coerced < schema["min"]:
            _fail(
                f"'{key}' = {coerced} is below minimum ({schema['min']})",
                fix=f"Set to at least {schema['min']} or remove the key",
            )
            issues += 1
        elif "max" in schema and coerced > schema["max"]:
            _fail(
                f"'{key}' = {coerced} exceeds maximum ({schema['max']})",
                fix=f"Set to at most {schema['max']} or remove the key",
            )
            issues += 1
        else:
            _ok(f"'{key}' = {coerced}")

    if issues == 0:
        _ok("All config values valid")
    return issues == 0


def check_benchmarks() -> None:
    """Display summary of recorded inference benchmarks."""
    _section("Benchmarks")
    bench_file = os.path.join(LLAMDROP_DIR, "benchmarks.json")
    if not os.path.exists(bench_file):
        print("  No benchmarks recorded yet.")
        print("  Chat with a model to record your first benchmark.")
        return

    try:
        with open(bench_file, encoding="utf-8") as f:
            data = json.load(f)
        if not data:
            print("  No benchmarks recorded yet.")
            return

        print(f"  {len(data)} model(s) benchmarked:\n")
        for filename, b in data.items():
            tps = b.get("gen_tps", 0)
            runs = b.get("runs", 0)
            last = b.get("last_run", "")
            name = filename.replace(".gguf", "")[:40]
            print(f"  ⚡ {int(tps)} t/s  ·  {name}")
            print(f"     {runs} run(s) averaged  ·  last: {last}")
    except (OSError, json.JSONDecodeError) as exc:
        _log.warning("Could not read benchmarks.json: %s", exc)
        _warn("Could not read benchmarks.json", str(exc))


def check_ollama():
    """Check if Ollama is installed and running (optional backend)."""
    _section("Ollama Backend (optional)")
    try:
        from backends.ollama import get_info

        info = get_info()
    except ImportError:
        _warn("Ollama backend module not found", fix="Re-run llamdrop update")
        return None

    if not info["installed"]:
        _warn("Ollama not installed", fix="Install from https://ollama.com — needed only on Linux/desktop")
        return None

    _ok("Ollama installed", info.get("version", ""))
    if not info["running"]:
        _warn("Ollama server not running", fix="Run: ollama serve")
        return False

    _ok("Ollama server running", info["api_url"])
    models = info["models"]
    if models:
        _ok(f"Models pulled: {len(models)}", ", ".join(models[:3]) + ("..." if len(models) > 3 else ""))
    else:
        _warn("No models pulled yet", fix="Run: ollama pull qwen2.5:3b")
    return True


def cleanup_partial_downloads(interactive: bool = True) -> None:
    """Scan and delete partial GGUF downloads under 50 MB."""
    if not os.path.isdir(MODELS_DIR):
        return

    all_gguf = [f for f in os.listdir(MODELS_DIR) if f.endswith(".gguf")]
    min_valid = 50 * 1024 * 1024
    partials = [f for f in all_gguf if os.path.getsize(os.path.join(MODELS_DIR, f)) < min_valid]

    if not partials:
        if not interactive:
            return
        print(f"\n  {GREEN}✓ No partial downloads found.{RESET}")
        return

    print(f"\n  {YELLOW}Found {len(partials)} partial download(s):{RESET}")
    for p in partials:
        size_mb = round(os.path.getsize(os.path.join(MODELS_DIR, p)) / 1024 / 1024, 1)
        print(f"    • {p} ({size_mb} MB)")

    if interactive:
        try:
            choice = input(f"\n  Delete these {len(partials)} partial files? (y/N): ").strip().lower()
            if choice == "y":
                for p in partials:
                    os.remove(os.path.join(MODELS_DIR, p))
                print(f"  {GREEN}✓ Cleaned up {len(partials)} files.{RESET}")
            else:
                print("  Cleanup skipped.")
        except (EOFError, KeyboardInterrupt):
            print("\n  Cleanup cancelled.")
    else:
        for p in partials:
            os.remove(os.path.join(MODELS_DIR, p))


def _run_release_installer() -> bool:
    """Download install.sh from the latest release and execute it with bash."""
    url = "https://github.com/DeVenLucaz/llamdrop/releases/latest/download/install.sh"
    try:
        try:
            from validation import validate_https_url
        except ImportError:
            from modules.validation import validate_https_url
        safe_url = validate_https_url(url, allowed_hosts=("github.com",))
        req = urllib.request.Request(safe_url, headers={"User-Agent": "llamdrop-doctor/0.10"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            script = resp.read().decode("utf-8")
        with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False, encoding="utf-8") as tmp:
            tmp.write(script)
            tmp_path = tmp.name
        try:
            res = subprocess.run(["bash", tmp_path], check=False)
            return res.returncode == 0
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
    except (urllib.error.URLError, OSError, UnicodeDecodeError, ValueError, subprocess.SubprocessError) as exc:
        _log.warning("Could not run release installer: %s", exc)
        return False


def _repair_models_catalog() -> bool:
    """Download models.json from the latest published GitHub release."""
    try:
        try:
            from updater import _fetch_text_with_retry, resolve_release_raw_url
        except ImportError:
            from modules.updater import _fetch_text_with_retry, resolve_release_raw_url

        _tag, release_raw = resolve_release_raw_url()
        if not release_raw:
            return False
        text = _fetch_text_with_retry(f"{release_raw}/models.json", timeout=15)
        if not text:
            return False
        json.loads(text)
        os.makedirs(os.path.dirname(MODELS_JSON) or LLAMDROP_DIR, exist_ok=True)
        tmp_path = MODELS_JSON + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp_path, MODELS_JSON)
        return True
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        _log.warning("Could not repair models.json: %s", exc)
        return False


def run_doctor() -> None:
    """Run all diagnostic checks and print a summary with optional auto-fix."""
    os.system("clear")
    print(f"\n  {BOLD}🦙 llamdrop doctor{RESET}")
    print("  Checking your install...\n")

    results: dict[str, Any] = {
        "binary": check_binary(),
        "ram": check_ram(),
        "storage": check_storage(),
        "dirs": check_directories(),
        "catalog": check_models_json(),
        "network": check_network(),
        "python": check_python(),
        "ollama": check_ollama(),
        "termux": check_termux_storage(),
        "models": check_partial_downloads(),
        "config": check_config(),
    }
    check_benchmarks()

    print(f"\n  {'─' * 42}")
    print(f"  {BOLD}Summary{RESET}\n")

    issues: list[str] = []
    if not results.get("binary"):
        issues.append("llama-cli binary missing or broken — re-run installer")
    ram_val = results.get("ram")
    if isinstance(ram_val, float) and ram_val < 0.8:
        issues.append("Critical RAM — close other apps before chatting")
    storage_val = results.get("storage")
    if isinstance(storage_val, float) and storage_val < 0.5:
        issues.append("Critical storage — delete old models")
    if not results.get("dirs"):
        issues.append("Directory permission issues — check chmod on ~/.llamdrop")
    if not results.get("catalog"):
        issues.append("models.json missing or corrupted")

    net = results.get("network")
    if isinstance(net, tuple):
        github_ok, hf_ok = net
        if not github_ok:
            issues.append("GitHub unreachable — updates/installer won't work")
        if not hf_ok:
            issues.append("HuggingFace unreachable — model downloads/search won't work")
    elif not net:
        issues.append("No network — downloads and updates won't work")

    if not results.get("python"):
        issues.append("Python version too old — upgrade to 3.8+")
    if results.get("ollama") is False:
        issues.append("Ollama installed but server not running — run: ollama serve")
    if not results.get("termux"):
        issues.append("Termux storage permission missing — run: termux-setup-storage")
    if not results.get("models"):
        issues.append("Partial/incomplete model files found — run 'llamdrop doctor --cleanup' to fix")
    if not results.get("config"):
        issues.append("config.json has invalid values — edit via Settings or delete the file")

    if not issues:
        print(f"  {GREEN}{BOLD}✓ Everything looks good!{RESET}")
        print("  llamdrop is healthy and ready to use.")
    else:
        print(f"  {YELLOW}Found {len(issues)} issue(s):{RESET}\n")
        for i, issue in enumerate(issues, 1):
            print(f"  {i}. {issue}")
        print("\n  Press 'F' to attempt auto-fix, or Enter to return.")
        try:
            import termios
            import tty

            fd = sys.stdin.fileno()
            old_settings = termios.tcgetattr(fd)
            try:
                tty.setraw(fd)
                ch = sys.stdin.read(1)
            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)

            if ch.lower() == "f":
                print("\n  Attempting auto-fix...")
                if not results.get("binary"):
                    print("  Fixing binary...")
                    if not _run_release_installer():
                        print("  Could not run installer from latest release.")
                if not results.get("dirs"):
                    print("  Fixing directories...")
                    os.makedirs(BIN_DIR, exist_ok=True)
                    os.makedirs(MODELS_DIR, exist_ok=True)
                    os.makedirs(SESSIONS_DIR, exist_ok=True)
                if not results.get("catalog"):
                    print("  Fixing models.json...")
                    if not _repair_models_catalog():
                        print("  Could not download models.json from latest release.")
                if not results.get("config"):
                    print("  Fixing config.json...")
                    cfg_path = os.path.join(LLAMDROP_DIR, "config.json")
                    if os.path.exists(cfg_path):
                        os.remove(cfg_path)
                if not results.get("termux"):
                    print("  Fixing termux storage...")
                    os.system("termux-setup-storage")
                print("  Auto-fix complete. Please re-run doctor to verify.\n")
        except (OSError, ImportError, AttributeError) as exc:
            _log.debug("Auto-fix prompt skipped (non-TTY): %s", exc)

    print("")
