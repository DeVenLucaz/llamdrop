"""
Tests for runtime modules: launcher, prober, ollama backend, battery, and ram_monitor.
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "modules")))

import battery
import launcher
import prober
import ram_monitor
from backends import ollama
from specs import DeviceProfile, Tier


class TestRuntimeModules(unittest.TestCase):
    def test_launcher_binary_vulkan_and_command_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            cli = os.path.join(tmp, "llama-cli")
            with open(cli, "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\n")
            os.chmod(cli, 0o755)

            model_path = os.path.join(tmp, "qwen3-Q4_K_M.gguf")
            iq_path = os.path.join(tmp, "qwen3-IQ3_M.gguf")
            for p in (model_path, iq_path):
                with open(p, "wb") as f:
                    f.write(b"gguf")

            with patch.object(launcher, "BIN_DIR", tmp):
                self.assertEqual(launcher.find_llama_binary(), cli)
                self.assertTrue(launcher.llama_is_installed())
                self.assertTrue(launcher.get_env()["LD_LIBRARY_PATH"].startswith(tmp))

                dp = DeviceProfile(
                    threads=4,
                    ctx_size=2048,
                    batch_size=256,
                    gpu_layers=999,
                    gpu_usable=True,
                    gpu_model="NVIDIA",
                    use_mmap=False,
                    use_flash_attn=True,
                    use_mlock=True,
                    tier=Tier.MID,
                )
                cmd, vinfo, layers = launcher.build_launch_command(model_path, dp)
                self.assertEqual(layers, 999)
                self.assertTrue(vinfo["available"])
                self.assertIn("--no-mmap", cmd)
                self.assertIn("--flash-attn", cmd)
                self.assertIn("--mlock", cmd)
                self.assertIn("--gpu-layers", cmd)

                cmd_iq, vinfo_iq, layers_iq = launcher.build_launch_command(iq_path, dp)
                self.assertEqual(layers_iq, 0)
                self.assertFalse(vinfo_iq["available"])
                self.assertNotIn("--gpu-layers", cmd_iq)

                l_cmd, _lv, status = launcher.launch_model(model_path, dp)
                self.assertEqual(status, "ok")
                self.assertIsNotNone(l_cmd)

                m_cmd, _mv, m_status = launcher.launch_model(os.path.join(tmp, "missing.gguf"), dp)
                self.assertIsNone(m_cmd)
                self.assertIn("not found", m_status)

                summary = launcher.get_launch_summary(dp, "Qwen3", "Q4_K_M", vinfo, 999, mmap_active=True)
                self.assertIn("999 layers offloaded", summary)
                summary_iq = launcher.get_launch_summary(dp, "Qwen3", "IQ3_M", vinfo_iq, 0)
                self.assertIn("incompatible with Vulkan", summary_iq)

        with patch.object(launcher.os.path, "exists", return_value=False), \
             patch.object(launcher.os.path, "isdir", return_value=False), \
             patch.object(launcher.subprocess, "run", return_value=MagicMock(returncode=0)):
            vk = launcher.detect_vulkan()
            self.assertTrue(vk["available"])
            self.assertEqual(vk["gpu_type"], "System Vulkan")

    def test_prober_run_probe_and_dynamic_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_cli = os.path.join(tmp, "llama-cli")
            fake_dummy = os.path.join(tmp, ".dummy_benchmark.gguf")
            with open(fake_cli, "w", encoding="utf-8") as f:
                f.write("")
            with open(fake_dummy, "w", encoding="utf-8") as f:
                f.write("")

            dp = DeviceProfile(threads=4)
            ok_proc = MagicMock(returncode=0, stderr="[ Prompt: 50.0 t/s | Generation: 20.0 t/s ]")
            with patch.object(prober, "DUMMY_MODEL_PATH", fake_dummy), \
                 patch.object(prober.subprocess, "run", return_value=ok_proc):
                self.assertEqual(prober.run_probe(dp, ngl=0), 20.0)

            timeout_exc = subprocess.TimeoutExpired(cmd="llama-cli", timeout=12, stderr="[ Generation: 12.5 t/s ]")
            with patch.object(prober.subprocess, "run", side_effect=timeout_exc):
                self.assertEqual(prober.run_probe(dp, ngl=0), 12.5)

            with patch.object(prober, "load_config", return_value={"backend": "vulkan"}):
                self.assertEqual(prober.dynamic_probe_backend(dp), "vulkan")

            with patch.object(prober, "load_config", return_value={"backend": "auto"}), \
                 patch.object(prober, "save_config") as mock_save, \
                 patch.object(prober.os.path, "exists", return_value=True), \
                 patch.object(prober, "download_dummy_model", return_value=True), \
                 patch.object(prober, "run_probe", side_effect=[10.0, 15.0]):
                with redirect_stdout(io.StringIO()):
                    chosen = prober.dynamic_probe_backend(dp)
            self.assertEqual(chosen, "vulkan")
            mock_save.assert_called_once()

    def test_ollama_backend_management_and_inference(self):
        with patch.object(ollama.subprocess, "run", return_value=MagicMock(returncode=0, stdout="ollama version 0.5\n")):
            self.assertTrue(ollama.is_ollama_installed())

        resp_tags = MagicMock(status=200)
        resp_tags.read.return_value = json.dumps({"models": [{"name": "qwen2.5:3b"}]}).encode("utf-8")
        resp_tags.__enter__.return_value = resp_tags
        resp_tags.__exit__.return_value = False

        with patch.object(ollama.urllib.request, "urlopen", return_value=resp_tags), \
             patch.object(ollama, "is_ollama_installed", return_value=True):
            self.assertTrue(ollama.is_ollama_running())
            self.assertTrue(ollama.is_available())
            self.assertEqual(ollama.list_models(), ["qwen2.5:3b"])
            self.assertTrue(ollama.model_is_pulled("qwen2.5:3b"))
            info = ollama.get_info()
            self.assertTrue(info["running"])
            self.assertEqual(info["models"], ["qwen2.5:3b"])

        resp_gen = MagicMock()
        resp_gen.read.return_value = json.dumps({
            "response": "Hello!",
            "eval_count": 20,
            "eval_duration": 1_000_000_000,
        }).encode("utf-8")
        resp_gen.__enter__.return_value = resp_gen
        resp_gen.__exit__.return_value = False

        dp = DeviceProfile(threads=4, ctx_size=1024, batch_size=128)
        with patch.object(ollama.urllib.request, "urlopen", return_value=resp_gen):
            raw, clean = ollama.run_inference("qwen2.5:3b", "hi", device_profile=dp)
        self.assertEqual(clean, "Hello!")
        self.assertEqual(ollama.parse_tps_from_response(raw), (20.0, 0.0))

        with patch.object(ollama.urllib.request, "urlopen", side_effect=urllib.error.URLError("refused")):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(ollama.run_inference("qwen2.5:3b", "hi"), (None, None))

        fake_proc = MagicMock(returncode=0, stdout=["pulling manifest\n", "success\n"])
        seen_lines = []
        with patch.object(ollama.subprocess, "Popen", return_value=fake_proc):
            ok, _msg = ollama.pull_model("qwen2.5:3b", on_progress=seen_lines.append)
        self.assertTrue(ok)
        self.assertEqual(seen_lines, ["pulling manifest", "success"])

    def test_battery_and_ram_monitor(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "capacity"), "w", encoding="utf-8") as f:
                f.write("12\n")
            with open(os.path.join(tmp, "status"), "w", encoding="utf-8") as f:
                f.write("Discharging\n")

            with patch.object(battery, "BATTERY_PATHS", [tmp]):
                self.assertEqual(battery.get_battery_percent(), 12)
                self.assertEqual(battery.get_battery_status(), "Discharging")
                self.assertIn("12% (Discharging)", battery.get_battery_line())
                ok, msg = battery.check_battery_before_chat(warn_below=15)
                self.assertFalse(ok)
                self.assertIn("12%", msg)

        tracker = battery.InferenceBatteryTracker()
        with patch.object(battery, "get_battery_percent", side_effect=[80, 78]):
            tracker.start()
            tracker.stop()
        self.assertEqual(tracker.drop, 2)
        self.assertEqual(tracker.format_drop(), "🔋 -2% this response")

        bar = ram_monitor.ram_bar(2.5, 8.0, width=10)
        self.assertIn("2.5GB free / 8.0GB", bar)
        self.assertEqual(ram_monitor.ram_warning_level(0.5), "critical")
        self.assertEqual(ram_monitor.ram_warning_level(1.2), "warn")
        self.assertEqual(ram_monitor.ram_warning_level(3.0), "ok")

        mon = ram_monitor.RamMonitor(warn_threshold_gb=1.5, critical_threshold_gb=0.8, interval_sec=0.01)
        with patch.object(ram_monitor, "read_available_ram_gb", return_value=0.6):
            mon._stop_flag.set()
            mon.samples.append(0.6)
            mon.min_seen_gb = 0.6
            mon.was_critical = True
        self.assertIn("min=0.6GB", mon.summary())
        self.assertIn("critical", mon.summary())

        with patch.object(
            ram_monitor,
            "read_ram_full",
            return_value={"total_gb": 8.0, "avail_gb": 3.0, "used_gb": 5.0, "used_pct": 62, "swap_free_gb": 1.0},
        ):
            with redirect_stdout(io.StringIO()):
                ram_monitor.print_ram_dashboard()


if __name__ == "__main__":
    unittest.main()
