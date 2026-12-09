"""
Tests for modules/downloader.py and modules/download_transport.py
"""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "modules")))

import downloader as dl


class TestDownloader(unittest.TestCase):
    def test_build_download_url(self):
        url = dl.build_download_url("Qwen/Qwen3-1.7B-GGUF", "qwen3-1.7b-q4_k_m.gguf")
        self.assertEqual(url, "https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/resolve/main/qwen3-1.7b-q4_k_m.gguf")

    def test_format_size(self):
        self.assertEqual(dl.format_size(512 * 1024), "512KB")
        self.assertEqual(dl.format_size(5 * 1024 * 1024), "5.0MB")
        self.assertEqual(dl.format_size(2 * 1024**3), "2.0GB")

    def test_smart_pick_variant_picks_best_fitting_and_fallback(self):
        model = {
            "variants": {
                "Q8_0": {"filename": "m-q8.gguf", "min_ram_gb": 6.0},
                "Q4_K_M": {"filename": "m-q4.gguf", "min_ram_gb": 3.0},
                "Q2_K": {"filename": "m-q2.gguf", "min_ram_gb": 1.8},
            }
        }
        with patch.object(dl, "_get_live_ram_gb", return_value=4.0):
            key, variant = dl.smart_pick_variant(model)
        self.assertEqual(key, "Q4_K_M")
        self.assertEqual(variant["filename"], "m-q4.gguf")

        # When nothing fits, falls back to smallest variant
        with patch.object(dl, "_get_live_ram_gb", return_value=1.0):
            key, _ = dl.smart_pick_variant(model)
        self.assertEqual(key, "Q2_K")

    def test_get_downloaded_models_and_model_is_downloaded(self):
        with tempfile.TemporaryDirectory() as tmp:
            small = os.path.join(tmp, "partial.gguf")
            dummy = os.path.join(tmp, ".dummy.gguf")
            valid = os.path.join(tmp, "real-model.gguf")

            with open(small, "wb") as f:
                f.write(b"0" * 1024)
            with open(dummy, "wb") as f:
                f.truncate(60 * 1024 * 1024)
            with open(valid, "wb") as f:
                f.truncate(55 * 1024 * 1024)

            with patch.object(dl, "get_models_dir", return_value=tmp):
                models = dl.get_downloaded_models()
                self.assertEqual(len(models), 1)
                self.assertEqual(models[0]["filename"], "real-model.gguf")
                self.assertTrue(dl.model_is_downloaded("real-model.gguf"))
                self.assertFalse(dl.model_is_downloaded("partial.gguf"))
                self.assertFalse(dl.model_is_downloaded("missing.gguf"))
                self.assertEqual(dl.get_local_file_size(valid), 55 * 1024 * 1024)
                self.assertEqual(dl.get_local_file_size(os.path.join(tmp, "missing")), 0)


if __name__ == "__main__":
    unittest.main()
