"""
llamdrop - ram_monitor.py
Live RAM monitor that runs in a separate thread during inference.
Shows a real-time bar that updates every second.
Also provides threshold alerts.
"""

import threading

# Centralized RAM utilities from specs.py
try:
    from specs import read_available_ram_gb, read_ram_full
except ImportError:
    # Minimal fallback if specs.py is missing or broken
    def read_available_ram_gb():
        try:
            with open("/proc/meminfo") as f:
                for line in f:
                    if line.startswith("MemAvailable"):
                        return round(int(line.split()[1]) / 1024 / 1024, 2)
        except (OSError, ValueError, IndexError):
            pass
        return 0.0

    def read_ram_full():
        avail = read_available_ram_gb()
        return {"total_gb": 0.0, "avail_gb": avail, "used_gb": 0.0, "used_pct": 0, "swap_free_gb": 0.0}


# ── RAM status rendering ──────────────────────────────────────────────────────

def ram_bar(avail_gb, total_gb, width=20):
    """
    Render a compact RAM bar string.
    e.g.  [████████░░░░░░░░░░░░] 3.2GB free
    """
    if total_gb <= 0:
        return f"RAM: {avail_gb}GB free"

    used_pct = max(0, min(100, int((total_gb - avail_gb) / total_gb * 100)))
    filled   = int(width * used_pct / 100)
    empty    = width - filled

    bar = "█" * filled + "░" * empty

    if avail_gb < 0.8:
        status = "🔴 CRITICAL"
    elif avail_gb < 1.5:
        status = "🟡 LOW"
    else:
        status = "🟢"

    return f"{status} [{bar}] {avail_gb}GB free / {total_gb}GB"


def ram_one_line():
    """Single-call convenience: returns a formatted RAM status line."""
    info = read_ram_full()
    return ram_bar(info["avail_gb"], info["total_gb"])


def ram_warning_level(avail_gb):
    """
    Returns: 'ok', 'warn', or 'critical'
    Used to decide whether to trim context or alert the user.
    """
    if avail_gb < 0.8:
        return "critical"
    elif avail_gb < 1.5:
        return "warn"
    return "ok"


# ── Live monitor thread ───────────────────────────────────────────────────────

class RamMonitor:
    """
    Background RAM monitor.
    Run it alongside inference to watch for dangerous RAM drops.

    Usage:
        monitor = RamMonitor(warn_threshold_gb=1.5, critical_threshold_gb=0.8)
        monitor.start()
        # ... run inference ...
        monitor.stop()
        if monitor.was_critical:
            print("RAM hit critical during inference!")
    """

    def __init__(self, warn_threshold_gb=1.5, critical_threshold_gb=0.8,
                 interval_sec=2.0):
        self.warn_threshold     = warn_threshold_gb
        self.critical_threshold = critical_threshold_gb
        self.interval           = interval_sec

        self._thread    = None
        self._stop_flag = threading.Event()

        self.was_warned   = False
        self.was_critical = False
        self.min_seen_gb  = float("inf")
        self.samples      = []

    def start(self):
        self._stop_flag.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_flag.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _loop(self):
        while not self._stop_flag.is_set():
            avail = read_available_ram_gb()
            self.samples.append(avail)

            if avail < self.min_seen_gb:
                self.min_seen_gb = avail

            if avail < self.critical_threshold:
                self.was_critical = True
                self.was_warned   = True
            elif avail < self.warn_threshold:
                self.was_warned = True

            self._stop_flag.wait(self.interval)

    def summary(self):
        """Return a summary string after monitoring."""
        if not self.samples:
            return "No RAM data collected."
        avg = round(sum(self.samples) / len(self.samples), 2)
        return (
            f"RAM during session: min={self.min_seen_gb}GB  avg={avg}GB  "
            f"{'⚠ Hit critical!' if self.was_critical else '🟢 Stable'}"
        )


# ── Standalone display ────────────────────────────────────────────────────────

def print_ram_dashboard():
    """
    Print a full RAM dashboard to the terminal.
    Used in the Device Info screen and on demand.
    """
    info = read_ram_full()
    bar  = ram_bar(info["avail_gb"], info["total_gb"], width=30)

    print(f"\n  {bar}")
    print(f"  Used:  {info['used_gb']}GB  ({info['used_pct']}%)")
    print(f"  Free:  {info['avail_gb']}GB")
    print(f"  Total: {info['total_gb']}GB")

    swap = info.get("swap_free_gb", 0)
    if swap > 0:
        print(f"  Swap:  {swap}GB free (zram/swap)")

    level = ram_warning_level(info["avail_gb"])
    if level == "critical":
        print("\n  ⚠ CRITICAL: Close all apps before running a model!")
    elif level == "warn":
        print("\n  ⚠ LOW RAM: Consider a smaller model or closing apps.")
    else:
        print("\n  ✓ RAM looks good for running a model.")
    print("")
