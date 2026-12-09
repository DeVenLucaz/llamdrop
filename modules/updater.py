"""
llamdrop - updater.py
Background update checker + full self-update command.

v0.5 additions:
- run_self_update(): pulls all scripts from GitHub, shows what changed
- get_changelog(): fetches CHANGELOG.md or version notes from GitHub
- Preserves models/, sessions/, bin/ — only updates code files
"""

import json
import os
import re
import time
import urllib.error
import urllib.request

try:
    from logger import get_logger
except ImportError:
    from modules.logger import get_logger

_log = get_logger(__name__)


GITHUB_RAW      = "https://raw.githubusercontent.com/DeVenLucaz/llamdrop/main"
MODELS_JSON_URL = f"{GITHUB_RAW}/models.json"
VERSION_URL     = f"{GITHUB_RAW}/llamdrop.py"
CHANGELOG_URL   = f"{GITHUB_RAW}/CHANGELOG.md"

LLAMDROP_DIR    = os.path.expanduser("~/.llamdrop")
LOCAL_MODELS    = os.path.join(LLAMDROP_DIR, "models.json")
UPDATE_CACHE    = os.path.join(LLAMDROP_DIR, ".update_check")
CHECK_INTERVAL  = 86400  # 24 hours

# All code files that self-update should pull
# Key: local path relative to LLAMDROP_DIR, Value: GitHub path
UPDATE_FILES = {
    "llamdrop.py": "llamdrop.py",
    "modules/__init__.py": "modules/__init__.py",
    "modules/logger.py": "modules/logger.py",
    "modules/device.py": "modules/device.py",
    "modules/browser.py": "modules/browser.py",
    "modules/downloader.py": "modules/downloader.py",
    "modules/download_transport.py": "modules/download_transport.py",
    "modules/launcher.py": "modules/launcher.py",
    "modules/chat.py": "modules/chat.py",
    "modules/chat_ui.py": "modules/chat_ui.py",
    "modules/prompts.py": "modules/prompts.py",
    "modules/inference.py": "modules/inference.py",
    "modules/ram_monitor.py": "modules/ram_monitor.py",
    "modules/hf_search.py": "modules/hf_search.py",
    "modules/i18n.py": "modules/i18n.py",
    "modules/updater.py": "modules/updater.py",
    "modules/benchmarks.py": "modules/benchmarks.py",
    "modules/doctor.py": "modules/doctor.py",
    "modules/doctor_checks.py": "modules/doctor_checks.py",
    "modules/config.py": "modules/config.py",
    "modules/battery.py": "modules/battery.py",
    "modules/filecontext.py": "modules/filecontext.py",
    "modules/specs.py": "modules/specs.py",
    "modules/specs_types.py": "modules/specs_types.py",
    "modules/specs_format.py": "modules/specs_format.py",
    "modules/hw_detect.py": "modules/hw_detect.py",
    "modules/tui_menu.py": "modules/tui_menu.py",
    "modules/views.py": "modules/views.py",
    "modules/prober.py": "modules/prober.py",
    "models.json": "models.json",
    "modules/backends/__init__.py": "modules/backends/__init__.py",
    "modules/backends/ollama.py": "modules/backends/ollama.py",
}

# Files that should NEVER be touched by update
PROTECTED_PATHS = {
    "models/",
    "sessions/",
    "bin/",
    ".update_check",
    ".version_notice",
    "benchmarks.json",
}


# ── Network helper ────────────────────────────────────────────────────────────

def _fetch_text(url, timeout=10):
    try:
        # Bust GitHub CDN cache so fresh pushes are seen immediately
        cache_bust = f"{'&' if '?' in url else '?'}_={int(time.time())}"
        req = urllib.request.Request(
            url + cache_bust,
            headers={
                "User-Agent":    "llamdrop/0.5",
                "Cache-Control": "no-cache",
                "Pragma":        "no-cache",
            }
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8")
    except (urllib.error.URLError, OSError, UnicodeDecodeError) as exc:
        _log.debug("Fetch failed for %s: %s", url, exc)
        return None


# ── Version helpers ───────────────────────────────────────────────────────────

def _extract_version(text):
    if not text:
        return None
    match = re.search(r'VERSION\s*=\s*["\']([^"\']+)["\']', text)
    return match.group(1) if match else None


def _version_tuple(v):
    try:
        return tuple(int(x.split("-")[0]) for x in v.split("."))
    except (AttributeError, ValueError):
        return (0, 0, 0)


def get_local_version():
    local_main = os.path.join(LLAMDROP_DIR, "llamdrop.py")
    try:
        with open(local_main, encoding="utf-8") as f:
            text = f.read()
        return _extract_version(text) or "0.0.0"
    except OSError:
        return "0.0.0"


def get_local_catalog_version():
    try:
        with open(LOCAL_MODELS, encoding="utf-8") as f:
            data = json.load(f)
        return data.get("version", "0.0.0")
    except (OSError, json.JSONDecodeError, AttributeError):
        return "0.0.0"


def _fetch_text_with_retry(url, timeout=15, retries=3):
    """Fetch URL text with retry logic. Returns text or None after all attempts fail."""
    for attempt in range(1, retries + 1):
        result = _fetch_text(url, timeout=timeout)
        if result is not None:
            return result
        if attempt < retries:
            import time
            time.sleep(2 * attempt)  # back-off: 2s, 4s
    return None


def check_app_version(current_version):
    """Check GitHub for the latest app version. Returns (latest_version, is_newer)."""
    text = _fetch_text_with_retry(VERSION_URL)
    if not text:
        return current_version, False
    latest = _extract_version(text)
    if not latest:
        return current_version, False
    is_newer = _version_tuple(latest) > _version_tuple(current_version)
    return latest, is_newer


# ── Background update ─────────────────────────────────────────────────────────

def _last_check_time():
    try:
        with open(UPDATE_CACHE, encoding="utf-8") as f:
            return float(f.read().strip())
    except (OSError, ValueError):
        return 0.0


def _save_check_time():
    try:
        os.makedirs(LLAMDROP_DIR, exist_ok=True)
        with open(UPDATE_CACHE, "w", encoding="utf-8") as f:
            f.write(str(time.time()))
    except OSError as exc:
        _log.debug("Could not save update check cache: %s", exc)


def should_check_for_updates():
    return time.time() - _last_check_time() > CHECK_INTERVAL


def check_catalog_update(silent=True):
    text = _fetch_text(MODELS_JSON_URL)
    if text is None:
        return "no_network"
    try:
        remote = json.loads(text)
    except json.JSONDecodeError:
        return "error"

    remote_ver = remote.get("version", "0.0.0")
    local_ver = get_local_catalog_version()

    if _version_tuple(remote_ver) <= _version_tuple(local_ver):
        _save_check_time()
        return "current"

    try:
        os.makedirs(LLAMDROP_DIR, exist_ok=True)
        with open(LOCAL_MODELS, "w", encoding="utf-8") as f:
            f.write(text)
        _save_check_time()
        return "updated"
    except OSError as exc:
        _log.warning("Failed updating local models.json: %s", exc)
        return "error"


def run_background_update(current_version):
    import threading

    def _do_check():
        if not should_check_for_updates():
            return
        check_catalog_update(silent=True)
        latest, is_newer = check_app_version(current_version)
        if is_newer:
            try:
                cache_file = os.path.join(LLAMDROP_DIR, ".version_notice")
                with open(cache_file, "w", encoding="utf-8") as f:
                    f.write(latest)
            except OSError as exc:
                _log.debug("Could not write version notice: %s", exc)

    t = threading.Thread(target=_do_check, daemon=True)
    t.start()
    return t


def get_pending_version_notice():
    cache_file = os.path.join(LLAMDROP_DIR, ".version_notice")
    try:
        with open(cache_file, encoding="utf-8") as f:
            version = f.read().strip()
        os.remove(cache_file)
        return version
    except OSError:
        return None


# ── Self-update command ───────────────────────────────────────────────────────

def run_self_update(current_version, verbose=True):
    """
    Full self-update — pulls all code files from GitHub main branch.

    Steps:
    1. Check GitHub for latest version
    2. Show what will be updated
    3. Confirm with user
    4. Pull each file, write atomically
    5. Report success/failures
    6. Never touch models/, sessions/, bin/

    Returns: 'updated', 'current', 'no_network', 'cancelled', 'error'
    """
    GREEN  = "\033[32m"
    YELLOW = "\033[33m"
    RED    = "\033[31m"
    CYAN   = "\033[36m"
    BOLD   = "\033[1m"
    RESET  = "\033[0m"

    def p(msg=""):
        print(msg)

    p(f"\n  {BOLD}llamdrop self-update{RESET}\n")
    p("  Checking GitHub for latest version...")

    # Step 1: Check version
    remote_main = _fetch_text_with_retry(VERSION_URL)
    if not remote_main:
        p(f"  {RED}✗ Could not reach GitHub. Check your connection.{RESET}")
        return "no_network"

    latest_version = _extract_version(remote_main)
    if not latest_version:
        p(f"  {RED}✗ Could not read version from GitHub.{RESET}")
        return "error"

    local_version = current_version
    is_newer = _version_tuple(latest_version) > _version_tuple(local_version)

    p(f"  Installed : v{local_version}")
    p(f"  Available : v{latest_version}")

    if not is_newer:
        p(f"\n  {GREEN}✓ Already up to date!{RESET}")
        # Still offer to refresh models.json
        _refresh_catalog_silent()
        return "current"

    p(f"\n  {YELLOW}New version available: v{latest_version}{RESET}")

    # Step 2: Show changelog if available
    changelog = _fetch_text(CHANGELOG_URL)
    if changelog:
        lines = changelog.splitlines()
        # Find the section for this version
        in_section = False
        shown = 0
        p(f"\n  {BOLD}What's new in v{latest_version}:{RESET}")
        for line in lines:
            if line.startswith("##") and latest_version in line:
                in_section = True
                continue
            if in_section:
                if line.startswith("##") and shown > 0:
                    break
                if line.strip():
                    p(f"  {line}")
                    shown += 1
                if shown >= 8:
                    p("  ...")
                    break

    # Step 3: Show what will be updated
    p(f"\n  {BOLD}Files to update:{RESET}")
    p(f"  {CYAN}Code files{RESET} — all modules, llamdrop.py, models.json")
    p(f"  {GREEN}Protected{RESET}  — models/, sessions/, bin/ (untouched)")

    # Step 4: Confirm
    p("")
    try:
        confirm = input("  Update now? (y/N): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        p("\n  Cancelled.")
        return "cancelled"

    if confirm != "y":
        p("  Cancelled.")
        return "cancelled"

    p("\n  Downloading updates...")

    # Bug #6 fix: resolve the actual install directory from this file's location
    # rather than always writing to ~/.llamdrop/.  If llamdrop is installed
    # somewhere else (e.g. /usr/local/lib/llamdrop or a custom prefix),
    # hardcoding ~/.llamdrop/ silently updates the wrong tree and reports
    # "✓ Updated" while the running binary is unchanged.
    _this_file   = os.path.abspath(__file__)           # .../modules/updater.py
    _modules_dir = os.path.dirname(_this_file)          # .../modules/
    _install_dir = os.path.dirname(_modules_dir)        # actual install root

    # Step 5: Pull and write each file
    success_count = 0
    fail_count    = 0
    skipped_count = 0

    for local_rel, github_rel in UPDATE_FILES.items():
        url       = f"{GITHUB_RAW}/{github_rel}"
        local_abs = os.path.join(_install_dir, local_rel)

        # Safety check — never overwrite protected paths
        is_protected = any(
            local_rel.startswith(p_) for p_ in PROTECTED_PATHS
        )
        if is_protected:
            skipped_count += 1
            continue

        content = _fetch_text_with_retry(url, timeout=15)
        if content is None:
            # Non-fatal — some files may not exist yet (new modules in future)
            if verbose:
                p(f"  {YELLOW}⚠ Skip{RESET}  {local_rel} (not found on GitHub)")
            skipped_count += 1
            continue

        # Write atomically — write to .tmp then rename
        tmp_path = local_abs + ".tmp"
        try:
            os.makedirs(os.path.dirname(local_abs), exist_ok=True)
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write(content)
            os.replace(tmp_path, local_abs)
            if verbose:
                p(f"  {GREEN}✓{RESET} {local_rel}")
            success_count += 1
        except OSError as e:
            if verbose:
                p(f"  {RED}✗{RESET} {local_rel} — {e}")
            fail_count += 1
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    # Step 6: Summary
    p("")
    p(f"  {'─' * 40}")
    p(f"  Updated  : {success_count} files")
    if skipped_count:
        p(f"  Skipped  : {skipped_count} files")
    if fail_count:
        p(f"  {RED}Failed   : {fail_count} files{RESET}")
    p("")

    if fail_count == 0:
        p(f"  {GREEN}{BOLD}✓ llamdrop updated to v{latest_version}{RESET}")
        p("  Restart llamdrop to use the new version.")
    else:
        p(f"  {YELLOW}⚠ Update partially completed. Some files failed.{RESET}")
        p("  Try again or reinstall with the install command.")

    _save_check_time()
    return "updated" if fail_count == 0 else "error"


def _refresh_catalog_silent():
    """Silently refresh models.json even when app is up to date."""
    text = _fetch_text(MODELS_JSON_URL)
    if not text:
        return
    try:
        remote = json.loads(text)
        remote_ver = remote.get("version", "0.0.0")
        local_ver = get_local_catalog_version()
        if _version_tuple(remote_ver) > _version_tuple(local_ver):
            with open(LOCAL_MODELS, "w", encoding="utf-8") as f:
                f.write(text)
    except (OSError, json.JSONDecodeError, AttributeError) as exc:
        _log.debug("Silent catalog refresh skipped: %s", exc)


def run_engine_update(verbose=True):
    """
    Independent llama.cpp Engine Update.
    Decoupled from main app update.
    """
    p = print if verbose else lambda *args, **kwargs: None
    from config import load_config
    config = load_config()
    platform = config.get("platform", "termux")

    p("\n  \033[1mUpdate llama.cpp engine\033[0m\n")
    if platform == "termux":
        p("  Running Termux package update for llama-cpp...")
        ret = os.system("pkg update -y llama-cpp llama-cpp-backend-vulkan")
        if ret == 0:
            p("  \033[32m✓ Engine successfully updated via Termux.\033[0m")
        else:
            p("  \033[31m✗ Engine update failed.\033[0m")
    else:
        p("  \033[33m⚠ Engine updates are currently only automated for Termux.\033[0m")
        p("  For Linux, please re-run install.sh or update via your package manager.")

