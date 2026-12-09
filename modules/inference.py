"""
llamdrop - inference.py
Subprocess execution, RAM/spinner watchers, and backend dispatch for chat inference.
"""

from __future__ import annotations

import ctypes
import gc
import os
import subprocess
import threading

try:
    from logger import get_logger
    from prompts import _extract_response, _print_response
except ImportError:
    from modules.logger import get_logger
    from modules.prompts import _extract_response, _print_response

try:
    from specs import read_available_ram_gb as get_available_ram_gb
except ImportError:
    def get_available_ram_gb() -> float:
        try:
            with open("/proc/meminfo", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemAvailable"):
                        return round(int(line.split()[1]) / 1024 / 1024, 2)
        except (OSError, ValueError, IndexError):
            pass
        return 0.0

_log = get_logger(__name__)

BIN_DIR = os.path.expanduser("~/.llamdrop/bin")


def _clean_memory(avail_gb: float | None = None, force: bool = False) -> None:
    """Release Python and OS memory when RAM is under pressure or force=True."""
    gc.collect()
    ram = avail_gb if avail_gb is not None else get_available_ram_gb()
    if force or ram < 1.5:
        try:
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except (OSError, AttributeError) as exc:
            _log.debug("malloc_trim unavailable: %s", exc)


def _get_env() -> dict[str, str]:
    """Build subprocess environment with ~/.llamdrop/bin prepended to LD_LIBRARY_PATH."""
    env = os.environ.copy()
    existing = env.get("LD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = BIN_DIR + (":" + existing if existing else "")
    return env


class ThinkingIndicator:
    """Prints an animated '🦙 Thinking...' spinner in a background thread."""

    FRAMES = ["🦙 Thinking   ", "🦙 Thinking.  ", "🦙 Thinking.. ", "🦙 Thinking..."]

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._spin, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        print("\r" + " " * 20 + "\r", end="", flush=True)

    def _spin(self) -> None:
        i = 0
        while not self._stop.is_set():
            frame = self.FRAMES[i % len(self.FRAMES)]
            print(f"\r  {frame}", end="", flush=True)
            i += 1
            self._stop.wait(0.4)


class _InferenceRamWatcher:
    """Background RAM watcher active during llama-cli inference."""

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.hit_critical = False
        self.hit_warn = False
        self.min_ram_gb = float("inf")

    def start(self) -> None:
        self._stop.clear()
        self.hit_critical = False
        self.hit_warn = False
        self.min_ram_gb = float("inf")
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _loop(self) -> None:
        while not self._stop.is_set():
            avail = get_available_ram_gb()
            if avail < self.min_ram_gb:
                self.min_ram_gb = avail
            if avail < 0.8:
                self.hit_critical = True
                self.hit_warn = True
            elif avail < 1.5:
                self.hit_warn = True
            self._stop.wait(1.5)


def _strip_interactive_flags(cmd: list[str]) -> list[str]:
    """Strip interactive/predict flags so non-interactive -p invocation is deterministic."""
    strip_flags = {"-i", "--interactive", "--interactive-first", "--no-interactive", "--color"}
    strip_with_value = {"-n", "--predict", "--n-predict"}
    clean_cmd: list[str] = []
    i = 0
    while i < len(cmd):
        arg = cmd[i]
        if arg in strip_flags:
            i += 1
            continue
        if arg in strip_with_value and i + 1 < len(cmd):
            i += 2
            continue
        clean_cmd.append(arg)
        i += 1
    return clean_cmd


def _run_inference(
    cmd: list[str],
    prompt: str,
    max_tokens: int = 300,
    temperature: float = 0.7,
) -> tuple[str | None, str | None]:
    """Execute llama-cli subprocess and return (raw_output, clean_response)."""
    clean_cmd = _strip_interactive_flags(cmd) + [
        "-p",
        prompt,
        "--predict",
        str(max_tokens),
        "--single-turn",
        "--no-display-prompt",
        "--simple-io",
        "--log-disable",
        "--temp",
        str(round(temperature, 2)),
        "--repeat-penalty",
        "1.1",
        "--repeat-last-n",
        "64",
        "-co",
        "off",
    ]

    proc = None
    try:
        proc = subprocess.Popen(
            clean_cmd,
            env=_get_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )

        stderr_lines: list[str] = []
        stdout_lines: list[str] = []

        def _collect_stderr() -> None:
            if proc and proc.stderr:
                for line in proc.stderr:
                    stderr_lines.append(line.rstrip())

        def _collect_stdout() -> None:
            if proc and proc.stdout:
                for line in proc.stdout:
                    stdout_lines.append(line)

        t_err = threading.Thread(target=_collect_stderr, daemon=True)
        t_out = threading.Thread(target=_collect_stdout, daemon=True)
        t_err.start()
        t_out.start()

        while t_out.is_alive():
            t_out.join(0.1)

        proc.wait()
        t_err.join(timeout=1)

        raw_output = "".join(stdout_lines)
        clean_response = _extract_response(raw_output)

        if not clean_response and stderr_lines:
            noise_prefixes = (
                "llama_model_loader",
                "llama_load_tensors",
                "llama_new_context",
                "ggml_",
                "build:",
                "system info:",
                "sampling params",
                "generate:",
                "main: llama",
                "main: build",
                "main: seed",
            )
            errors = [
                ln
                for ln in stderr_lines
                if ln.strip() and not any(ln.lower().startswith(p) for p in noise_prefixes)
            ]
            if errors:
                print("\n  ⚠ Model error output:")
                for ln in errors[-10:]:
                    print(f"    {ln}")

            unsupported = any(
                "unknown argument" in ln.lower()
                or "unrecognized" in ln.lower()
                or "invalid option" in ln.lower()
                for ln in stderr_lines
            )
            if unsupported:
                retry_cmd = [
                    a
                    for a in clean_cmd
                    if a
                    not in (
                        "--single-turn",
                        "--no-display-prompt",
                        "--simple-io",
                        "--log-disable",
                    )
                ]
                print("\n  ↩ Retrying without unsupported flags...")
                try:
                    proc2 = subprocess.Popen(
                        retry_cmd,
                        env=_get_env(),
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                    )
                    retry_lines: list[str] = []

                    def _collect_retry() -> None:
                        if proc2.stdout:
                            for line in proc2.stdout:
                                retry_lines.append(line)

                    t_retry = threading.Thread(target=_collect_retry, daemon=True)
                    t_retry.start()
                    t_retry.join()
                    proc2.wait()
                    raw_output = "".join(retry_lines)
                    clean_response = _extract_response(raw_output)
                except (OSError, subprocess.SubprocessError) as exc:
                    _log.warning("Fallback inference retry failed: %s", exc)

        return raw_output, clean_response

    except KeyboardInterrupt:
        if proc is not None:
            try:
                proc.terminate()
            except OSError:
                pass
        return None, None
    except (OSError, subprocess.SubprocessError) as exc:
        _log.error("Error launching model: %s", exc)
        print(f"\n  Error launching model: {exc}")
        return None, None


def _dispatch_inference(
    cmd,
    prompt: str,
    max_tokens: int,
    temperature: float,
    device_profile,
    ollama_model: str | None = None,
):
    """Route inference to Ollama (if configured) or llama.cpp subprocess."""
    if ollama_model:
        try:
            from backends.ollama import run_inference as ollama_infer

            raw_out, clean_response = ollama_infer(
                ollama_model, prompt, max_tokens, temperature, device_profile
            )
            return raw_out, clean_response, "ollama"
        except ImportError:
            _log.debug("Ollama backend not available; falling back to llama.cpp")

    if not cmd:
        return None, "[no response — llama.cpp cmd not provided]", "none"
    raw_out, clean_response = _run_inference(cmd, prompt, max_tokens, temperature)
    return raw_out, clean_response, "llama.cpp"


def _launch_llama(
    cmd,
    prompt: str,
    max_tokens: int = 300,
    temperature: float = 0.7,
    thinking_indicator=None,
):
    """Compatibility shim — delegates to _run_inference()."""
    raw_out, clean_response = _run_inference(cmd, prompt, max_tokens, temperature) or (None, None)
    if thinking_indicator is not None:
        thinking_indicator.stop()
    if clean_response:
        _print_response(clean_response)
    return raw_out, clean_response
