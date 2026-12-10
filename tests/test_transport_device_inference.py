"""
Tests for download_transport, hw_detect, device, inference, and specs.build_device_profile.
"""
import io
import os
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "modules")))

import device
import download_transport as dt
import hw_detect
import inference
import specs
from specs_types import DeviceProfile, GPUVendor, Platform, Tier


class TestTransportDeviceInference(unittest.TestCase):
    def test_download_transport_helpers_and_urllib(self):
        resp_head = MagicMock()
        resp_head.headers = {"Content-Length": "2048"}
        resp_head.__enter__.return_value = resp_head
        resp_head.__exit__.return_value = False
        with patch.object(dt.urllib.request, "urlopen", return_value=resp_head):
            self.assertEqual(dt.get_remote_file_size("https://huggingface.co/m.gguf"), 2048)

        with patch.object(dt.urllib.request, "urlopen", side_effect=urllib.error.URLError("down")):
            self.assertEqual(dt.get_remote_file_size("https://huggingface.co/m.gguf"), 0)

        out = io.StringIO()
        with redirect_stdout(out):
            dt.draw_progress(512 * 1024, 2 * 1024 * 1024, speed_bps=1024 * 100, elapsed_secs=5)
            dt.draw_progress(512 * 1024, 0)
        self.assertIn("25%", out.getvalue())
        self.assertIn("Downloading...", out.getvalue())

        with tempfile.TemporaryDirectory() as tmp:
            dest = os.path.join(tmp, "model.gguf")
            fake_resp = MagicMock(status=200)
            fake_resp.read.side_effect = [b"hello ", b"world", b""]
            with patch.object(dt.urllib.request, "urlopen", return_value=fake_resp), \
                 redirect_stdout(io.StringIO()):
                ok, status = dt._download_with_urllib("https://huggingface.co/m.gguf", dest, resume_from=10, total_size=11)
            self.assertTrue(ok)
            self.assertEqual(status, "ok")
            with open(dest, "rb") as f:
                self.assertEqual(f.read(), b"hello world")

            with patch.object(dt.urllib.request, "urlopen", side_effect=KeyboardInterrupt), \
                 redirect_stdout(io.StringIO()):
                ok_int, status_int = dt._download_with_urllib("https://huggingface.co/m.gguf", dest)
            self.assertFalse(ok_int)
            self.assertEqual(status_int, "interrupted")
            self.assertFalse(os.path.exists(dest))

        with patch.object(dt.subprocess, "run", return_value=MagicMock(returncode=0)):
            self.assertTrue(dt._wget_available())
            with redirect_stdout(io.StringIO()):
                self.assertEqual(dt._download_with_wget("https://example.com/a", "out.gguf"), (True, "ok"))

        with patch.object(dt.subprocess, "run", return_value=MagicMock(returncode=1)), \
             redirect_stdout(io.StringIO()):
            ok_w, _msg_w = dt._download_with_wget("https://example.com/a", "out.gguf")
            self.assertFalse(ok_w)

    def test_hw_detect_cpu_gpu_android_and_specs_build(self):
        cpuinfo = "processor\t: 0\nprocessor\t: 1\nHardware\t: MT6853\nFeatures\t: fp asimd\n"
        with tempfile.NamedTemporaryFile("w", encoding="utf-8") as f:
            f.write(cpuinfo)
            f.flush()
            orig_open = open

            def fake_open(path, *args, **kwargs):
                if path == "/proc/cpuinfo":
                    return orig_open(f.name, *args, **kwargs)
                return orig_open(path, *args, **kwargs)

            with patch("builtins.open", side_effect=fake_open), \
                 patch.object(hw_detect.platform, "machine", return_value="aarch64"), \
                 patch.object(hw_detect.subprocess, "run", return_value=MagicMock(stdout="MT6853\n")):
                cpu = hw_detect._detect_cpu(Platform.TERMUX)
        self.assertEqual(cpu["model"], "MediaTek Dimensity 800U")
        self.assertEqual(cpu["cores"], 2)
        self.assertIn("neon", cpu["flags"])

        with patch.object(hw_detect.subprocess, "run", return_value=MagicMock(stdout="mali\n")):
            gpu_mali = hw_detect._detect_gpu(Platform.TERMUX)
        self.assertEqual(gpu_mali["vendor"], GPUVendor.MALI)
        self.assertFalse(gpu_mali["usable"])

        with patch.object(hw_detect.shutil, "which", side_effect=lambda c: "/usr/bin/nvidia-smi" if c == "nvidia-smi" else None), \
             patch.object(hw_detect.subprocess, "run", return_value=MagicMock(returncode=0, stdout="RTX 4060, 8192 MiB\n")):
            gpu_nv = hw_detect._detect_gpu(Platform.DEBIAN)
        self.assertEqual(gpu_nv["vendor"], GPUVendor.NVIDIA)
        self.assertTrue(gpu_nv["usable"])

        with patch.object(hw_detect.shutil, "which", side_effect=lambda c: "/usr/bin/lspci" if c == "lspci" else None), \
             patch.object(hw_detect.subprocess, "run", return_value=MagicMock(returncode=0, stdout="VGA compatible controller: AMD Radeon\n")):
            gpu_amd = hw_detect._detect_gpu(Platform.ARCH)
        self.assertEqual(gpu_amd["vendor"], GPUVendor.AMD_VULKAN)

        with patch.object(hw_detect.subprocess, "run", side_effect=[
            MagicMock(stdout="33\n"),
            MagicMock(stdout="CPH2213\n"),
            MagicMock(stdout="MT6853\n"),
        ]):
            meta = hw_detect._detect_android_meta()
        self.assertEqual(meta["api"], 33)
        self.assertEqual(meta["model"], "CPH2213")

        storage = hw_detect._detect_storage()
        self.assertGreaterEqual(storage["total_gb"], 0.0)

        with patch.object(specs, "detect_platform", return_value=Platform.TERMUX), \
             patch.object(specs, "_detect_ram", return_value={"total_gb": 8.0, "avail_gb": 3.0, "effective_gb": 3.6, "swap_free_gb": 1.0}), \
             patch.object(specs, "_detect_cpu", return_value={"model": "Dimensity", "cores": 8, "arch": "aarch64", "flags": ["neon"], "big_cores": 2}), \
             patch.object(specs, "_detect_gpu", return_value={"vendor": GPUVendor.MALI, "model": "Mali", "vram_mb": 0, "usable": False, "note": "disabled"}), \
             patch.object(specs, "_detect_android_meta", return_value={"api": 33, "model": "Phone", "soc": "mt6853"}), \
             patch.object(specs, "_detect_storage", return_value={"free_gb": 10.0, "total_gb": 64.0}):
            dp = specs.build_device_profile()
        self.assertEqual(dp.tier, Tier.MID)
        self.assertEqual(dp.threads, 2)
        self.assertFalse(dp.use_mmap)
        self.assertEqual(specs.select_batch_size(Tier.HIGH), 512)

    def test_legacy_device_profile_and_summary(self):
        with patch.object(device, "get_ram_info", return_value={"total_gb": 8.0, "available_gb": 4.2, "effective_avail_gb": 4.8, "swap_free_gb": 1.0, "ok": True}), \
             patch.object(device, "get_cpu_info", return_value={"chip": "Snapdragon 8 Gen 2", "cores": 8, "arch": "aarch64", "ok": True}), \
             patch.object(device, "get_storage_info", return_value={"free_gb": 20.0, "total_gb": 128.0, "ok": True}), \
             patch.object(device, "detect_platform", return_value="termux"), \
             patch.object(device, "_detect_ollama", return_value={"installed": False, "running": False, "models": []}):
            prof = device.get_device_profile()
        self.assertEqual(prof["device_class"], "mid")
        self.assertEqual(prof["max_tier"], 2)
        self.assertIn("Snapdragon 8 Gen 2", device.format_profile_summary(prof))
        self.assertIn("Dimensity", device.format_profile_summary(DeviceProfile(cpu_model="Dimensity", swap_free_gb=1.0)))

        rec_low = device.get_tier_recommendation("ultra_low", {"running": False})
        self.assertEqual(rec_low["model_tier"], 1)
        rec_mid = device.get_tier_recommendation("mid", {"running": True})
        self.assertEqual(rec_mid["backend"], "ollama")

    def test_inference_runner_and_dispatch(self):
        self.assertIn("LD_LIBRARY_PATH", inference._get_env())
        inference._clean_memory(avail_gb=4.0, force=False)

        ind = inference.ThinkingIndicator()
        with redirect_stdout(io.StringIO()):
            ind.stop()

        watcher = inference._InferenceRamWatcher()
        with patch.object(inference, "get_available_ram_gb", return_value=0.6):
            watcher._stop.clear()
            orig_wait = watcher._stop.wait
            watcher._stop.wait = lambda _t: watcher._stop.set()  # type: ignore[method-assign]
            watcher._loop()
            watcher._stop.wait = orig_wait  # type: ignore[method-assign]
        self.assertTrue(watcher.hit_critical)

        fake_proc = MagicMock(
            stdout=["<|im_start|>assistant\nHi user\n<|im_end|>\n"],
            stderr=[],
        )
        with patch.object(inference.subprocess, "Popen", return_value=fake_proc):
            raw, clean = inference._run_inference(["llama-cli", "-m", "m.gguf"], "hello")
        self.assertEqual(clean, "Hi user")
        self.assertIn("Hi user", raw)

        err_proc = MagicMock(stdout=[], stderr=["error: unrecognized option --single-turn\n"])
        retry_proc = MagicMock(stdout=["<|im_start|>assistant\nRecovered\n<|im_end|>\n"], stderr=[])
        with patch.object(inference.subprocess, "Popen", side_effect=[err_proc, retry_proc]), \
             redirect_stdout(io.StringIO()):
            _r2, clean2 = inference._run_inference(["llama-cli", "-m", "m.gguf"], "hello")
        self.assertEqual(clean2, "Recovered")

        with patch.object(inference.subprocess, "Popen", side_effect=OSError("no binary")), \
             redirect_stdout(io.StringIO()):
            self.assertEqual(inference._run_inference(["llama-cli"], "hello"), (None, None))

        self.assertEqual(inference._dispatch_inference(None, "hi", 10, 0.7, DeviceProfile())[2], "none")
        with patch.object(inference, "_run_inference", return_value=("raw", "clean")), \
             redirect_stdout(io.StringIO()):
            self.assertEqual(inference._dispatch_inference(["llama-cli"], "hi", 10, 0.7, DeviceProfile()), ("raw", "clean", "llama.cpp"))
            self.assertEqual(inference._launch_llama(["llama-cli"], "hi"), ("raw", "clean"))


if __name__ == "__main__":
    unittest.main()
