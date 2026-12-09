"""
Tests for modules/config.py
"""
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "modules")))

import config as cfg
from specs import DeviceProfile


class TestConfig(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg_dir = self.tmp.name
        self.cfg_file = os.path.join(self.cfg_dir, "config.json")
        self.patches = [
            patch.object(cfg, "LLAMDROP_DIR", self.cfg_dir),
            patch.object(cfg, "CONFIG_FILE", self.cfg_file),
            patch.object(cfg, "_config_cache", None),
            patch.object(cfg, "_config_mtime", None),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_defaults_when_missing(self):
        loaded = cfg.load_config(force=True)
        self.assertIsNone(loaded["threads"])
        self.assertEqual(loaded["max_tokens"], 512)
        self.assertEqual(loaded["temperature"], 0.7)
        self.assertTrue(loaded["auto_save_sessions"])
        self.assertFalse(loaded["allow_thermal_melt"])

    def test_clamping_and_invalid_type_fallback(self):
        with open(self.cfg_file, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "threads": 999,
                    "context_size": 16,
                    "temperature": "not-a-float",
                    "max_tokens": 5000,
                },
                f,
            )
        loaded = cfg.load_config(force=True)
        self.assertEqual(loaded["threads"], 32)
        self.assertEqual(loaded["context_size"], 128)
        self.assertEqual(loaded["temperature"], 0.7)
        self.assertEqual(loaded["max_tokens"], 2048)

    def test_corrupt_json_falls_back_to_defaults(self):
        with open(self.cfg_file, "w", encoding="utf-8") as f:
            f.write("{invalid json")
        loaded = cfg.load_config(force=True)
        self.assertEqual(loaded["warn_battery_below"], 15)

    def test_save_config_merges_and_invalidates_cache(self):
        cfg.save_config({"threads": 6})
        cfg.save_config({"temperature": 0.4})
        loaded = cfg.load_config()
        self.assertEqual(loaded["threads"], 6)
        self.assertEqual(loaded["temperature"], 0.4)

    def test_create_default_config(self):
        cfg.create_default_config()
        self.assertTrue(os.path.exists(self.cfg_file))
        self.assertTrue(os.path.exists(self.cfg_file.replace(".json", "_README.txt")))

    def test_apply_to_device_profile_dataclass_and_dict(self):
        cfg.save_config({"threads": 6, "context_size": 2048, "batch_size": 256, "backend": "cpu"})
        dp = DeviceProfile(threads=2, ctx_size=1024, batch_size=128, gpu_layers=999, gpu_usable=True)
        cfg.apply_to_device_profile(dp)
        self.assertEqual(dp.threads, 6)
        self.assertEqual(dp.ctx_size, 2048)
        self.assertEqual(dp.batch_size, 256)
        self.assertEqual(dp.gpu_layers, 0)
        self.assertFalse(dp.gpu_usable)

        legacy = {"optimal_threads": 2, "safe_context": 512, "safe_batch": 64}
        cfg.apply_to_device_profile(legacy)
        self.assertEqual(legacy["optimal_threads"], 6)
        self.assertEqual(legacy["safe_context"], 2048)
        self.assertEqual(legacy["safe_batch"], 256)


if __name__ == "__main__":
    unittest.main()
