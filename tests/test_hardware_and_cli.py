"""
Tests for specs, hw_detect, i18n, tui_menu, and llamdrop CLI subcommands.
"""
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT_DIR)
sys.path.insert(0, os.path.join(ROOT_DIR, "modules"))

import hw_detect
import i18n
import llamdrop
import specs
import tui_menu
from specs_types import Backend, DeviceProfile, GPUVendor, Platform, Tier


class TestHardwareAndCLI(unittest.TestCase):
    def test_specs_backend_selection_and_dp_helpers(self):
        self.assertEqual(
            specs.select_backend(Platform.TERMUX, GPUVendor.MALI, False, ["neon"])[0],
            Backend.LLAMA_CPP_TERMUX_PKG,
        )
        self.assertEqual(
            specs.select_backend(Platform.DEBIAN, GPUVendor.NVIDIA, True, [])[0],
            Backend.LLAMA_CPP_CUDA,
        )
        self.assertEqual(
            specs.select_backend(Platform.ARCH, GPUVendor.AMD_ROCM, True, [])[0],
            Backend.LLAMA_CPP_ROCM,
        )
        self.assertEqual(
            specs.select_backend(Platform.LINUX, GPUVendor.AMD_VULKAN, True, [])[0],
            Backend.LLAMA_CPP_VULKAN,
        )
        self.assertEqual(
            specs.select_backend(Platform.LINUX, GPUVendor.INTEL_ARC, True, [])[0],
            Backend.IPEX_LLM,
        )
        self.assertEqual(
            specs.select_backend(Platform.LINUX, GPUVendor.NONE, False, ["avx512f"])[0],
            Backend.LLAMA_CPP_CPU,
        )

        self.assertEqual(specs.select_gpu_layers(True), 999)
        self.assertEqual(specs.select_gpu_layers(False), 0)
        self.assertFalse(specs.select_mmap(Platform.TERMUX))
        self.assertTrue(specs.select_mmap(Platform.DEBIAN))
        self.assertTrue(specs.select_flash_attn(Backend.LLAMA_CPP_CUDA))
        self.assertTrue(specs.select_mlock(16.0, Tier.HIGH))

        dp = DeviceProfile(
            ram_total_gb=8.0,
            ram_effective_gb=4.2,
            cpu_model="Dimensity",
            threads=4,
            ctx_size=2048,
            batch_size=256,
            tier=Tier.MID,
        )
        self.assertEqual(specs.dp_ram_avail_gb(dp), 4.2)
        self.assertEqual(specs.dp_ram_total_gb(dp), 8.0)
        self.assertEqual(specs.dp_cpu_name(dp), "Dimensity")
        self.assertEqual(specs.dp_threads(dp), 4)
        self.assertEqual(specs.dp_ctx(dp), 2048)
        self.assertEqual(specs.dp_batch(dp), 256)
        self.assertEqual(specs.dp_tier(dp), Tier.MID)

        legacy = {
            "ram": {"total_gb": 4.0, "effective_avail_gb": 2.1},
            "cpu": {"chip": "ARMv8"},
            "optimal_threads": 2,
            "safe_context": 1024,
            "safe_batch": 128,
            "device_class": Tier.LOW,
        }
        self.assertEqual(specs.dp_ram_avail_gb(legacy), 2.1)
        self.assertEqual(specs.dp_cpu_name(legacy), "ARMv8")
        self.assertEqual(specs.dp_threads(legacy), 2)
        self.assertEqual(specs.dp_tier(legacy), Tier.LOW)

    def test_hw_detect_ram_and_platform(self):
        meminfo = "MemTotal:       8000000 kB\nMemAvailable:   3000000 kB\nSwapFree:       1048576 kB\n"
        with tempfile.NamedTemporaryFile("w", encoding="utf-8") as f:
            f.write(meminfo)
            f.flush()
            orig_open = open

            def fake_open(path, *args, **kwargs):
                if path == "/proc/meminfo":
                    return orig_open(f.name, *args, **kwargs)
                return orig_open(path, *args, **kwargs)

            with patch("builtins.open", side_effect=fake_open):
                ram = hw_detect.read_ram_full()
        self.assertGreater(ram["total_gb"], 7.0)
        self.assertGreater(ram["avail_gb"], 2.5)
        self.assertGreater(ram["effective_gb"], ram["avail_gb"])

        with patch.object(hw_detect.os.path, "isdir", return_value=False), \
             patch.object(hw_detect.os.path, "exists", side_effect=lambda p: p == "/etc/arch-release"):
            self.assertEqual(hw_detect.detect_platform(), Platform.ARCH)

    def test_i18n_and_tui_menu_and_cli_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            lang_file = os.path.join(tmp, ".language")
            with patch.object(i18n, "LANG_FILE", lang_file), \
                 patch.object(i18n, "_current_lang", "en"):
                i18n.save_language("hi")
                self.assertEqual(i18n.load_language(), "hi")
                self.assertTrue(len(i18n.t("menu_chat")) > 0)
                self.assertEqual(i18n.t("missing_key_xyz"), "missing_key_xyz")
                self.assertIn("en", i18n.get_available_langs())
                with patch("builtins.input", return_value="1"), redirect_stdout(io.StringIO()):
                    self.assertEqual(i18n.choose_language_menu(), "en")

        items = tui_menu.get_menu_items(DeviceProfile())
        self.assertEqual(llamdrop._menu_index(items, "🚀"), 0)
        self.assertEqual(llamdrop._menu_index(items, "NONEXISTENT", fallback=-1), -1)
        self.assertIn("hello", tui_menu.c(tui_menu.GREEN, "hello"))

        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as cm_ver:
            llamdrop._handle_cli_command(["llamdrop", "--version"])
        self.assertEqual(cm_ver.exception.code, 0)
        self.assertIn(llamdrop.VERSION, out.getvalue())

        out_help = io.StringIO()
        with redirect_stdout(out_help), self.assertRaises(SystemExit) as cm_help:
            llamdrop._handle_cli_command(["llamdrop", "--help"])
        self.assertEqual(cm_help.exception.code, 0)
        self.assertIn("Commands:", out_help.getvalue())

        out_specs = io.StringIO()
        with patch.object(llamdrop, "build_device_profile", return_value=DeviceProfile()), \
             redirect_stdout(out_specs), \
             self.assertRaises(SystemExit) as cm_specs:
            llamdrop._handle_cli_command(["llamdrop", "specs"])
        self.assertEqual(cm_specs.exception.code, 0)
        self.assertIn("DEVICE PROFILE", out_specs.getvalue())

        self.assertFalse(llamdrop._handle_cli_command(["llamdrop"]))


if __name__ == "__main__":
    unittest.main()
