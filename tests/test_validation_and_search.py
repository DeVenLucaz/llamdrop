"""
Tests for modules/validation.py, modules/hf_search.py, and boundary guards in downloader/chat.
"""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "modules")))

import chat
import downloader
import hf_search
import validation
from specs import DeviceProfile


class TestValidationAndSearch(unittest.TestCase):
    def test_validate_hf_repo_id_and_url(self):
        self.assertEqual(validation.validate_hf_repo_id(" Qwen/Qwen3-0.6B-GGUF "), "Qwen/Qwen3-0.6B-GGUF")
        for bad_repo in ("", "../etc", "owner/repo/extra", "owner/../repo", "onlyone", "bad repo/x", 123):
            with self.assertRaises(ValueError):
                validation.validate_hf_repo_id(bad_repo)  # type: ignore[arg-type]

        self.assertEqual(
            validation.validate_hf_url("https://huggingface.co/Qwen/Qwen3-4B-GGUF"),
            "https://huggingface.co/Qwen/Qwen3-4B-GGUF",
        )
        for bad_url in (
            "http://huggingface.co/Qwen/Qwen3-4B-GGUF",
            "file:///etc/passwd",
            "https://evil.example.com/Qwen/Qwen3",
            "https://user:pass@huggingface.co/Qwen/Qwen3",
            "https://huggingface.co/Qwen/../etc/passwd",
            "https://huggingface.co/a b",
        ):
            with self.assertRaises(ValueError):
                validation.validate_hf_url(bad_url)

    def test_sanitize_filename_session_and_safe_path(self):
        self.assertEqual(validation.sanitize_filename("model-q4.gguf", (".gguf",)), "model-q4.gguf")
        for bad_name in ("", "../x.gguf", "dir/x.gguf", "dir\\x.gguf", ".hidden.gguf", "x\x00.gguf"):
            with self.assertRaises(ValueError):
                validation.sanitize_filename(bad_name)
        with self.assertRaises(ValueError):
            validation.sanitize_filename("notes.txt", (".gguf",))

        self.assertEqual(validation.validate_session_name("chat_2026-01"), "chat_2026-01")
        for bad_sess in ("", "../evil", "a/b", "bad name"):
            with self.assertRaises(ValueError):
                validation.validate_session_name(bad_sess)

        with tempfile.TemporaryDirectory() as tmp:
            ok_path = validation.resolve_safe_path(tmp, "sub.json")
            self.assertEqual(ok_path, os.path.join(os.path.realpath(tmp), "sub.json"))
            for bad_rel in ("", "/etc/passwd", "../outside.json", "."):
                with self.assertRaises(ValueError):
                    validation.resolve_safe_path(tmp, bad_rel)

    def test_downloader_and_chat_enforce_validation(self):
        with self.assertRaises(ValueError):
            downloader.build_download_url("../evil", "model.gguf")
        with self.assertRaises(ValueError):
            downloader.build_download_url("Qwen/Qwen3", "../../evil.gguf")
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(chat, "SESSIONS_DIR", tmp):
                with self.assertRaises(ValueError):
                    chat.save_session("../../escape", "qwen.gguf", [])

    def test_hf_search_helpers_and_search_flows(self):
        self.assertEqual(hf_search._estimate_params_from_name("bartowski/Qwen3-1.7B-GGUF"), 1.7)
        self.assertIsNone(hf_search._estimate_params_from_name("custom-model"))
        self.assertIsNone(hf_search._estimate_ram_from_size_gb(0, "Q4_K_M"))
        self.assertEqual(hf_search._estimate_ram_from_size_gb(2.0, "Q4_K_M"), 2.8)
        self.assertEqual(hf_search._parse_quant_from_filename("m-IQ3_M.gguf"), "IQ3_M")
        self.assertEqual(hf_search._parse_quant_from_filename("m-Q4_K_M.gguf"), "Q4_K_M")
        self.assertEqual(hf_search._parse_quant_from_filename("m-Q4_0.gguf"), "Q4_0")
        self.assertEqual(hf_search._parse_quant_from_filename("plain.gguf"), "UNKNOWN")

        sibs = [
            {"rfilename": "README.md", "size": 100},
            {"rfilename": "m-Q4_K_M.gguf", "size": int(1.0 * 1024**3)},
            {"rfilename": "m-Q8_0.gguf", "size": int(4.0 * 1024**3)},
        ]
        variants = hf_search._size_gb_from_siblings(sibs)
        self.assertEqual(set(variants.keys()), {"Q4_K_M", "Q8_0"})

        fake_item = {
            "modelId": "bartowski/Qwen3-3B-GGUF",
            "downloads": 1200,
            "cardData": {"license": "apache-2.0"},
            "siblings": sibs,
        }
        profile = DeviceProfile(ram_effective_gb=4.5)
        with patch.object(hf_search, "_get", return_value=fake_item) as mock_get:
            res = hf_search.search_hf_models("https://huggingface.co/bartowski/Qwen3-3B-GGUF", profile)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["_best_variant_key"], "Q4_K_M")
        self.assertEqual(res[0]["_compatibility"], "excellent")
        self.assertIn("bartowski/Qwen3-3B-GGUF", mock_get.call_args[0][0])

        tiny_profile = DeviceProfile(ram_effective_gb=1.0)
        with patch.object(hf_search, "_get", return_value=[fake_item]):
            res_small = hf_search.search_hf_models("qwen3", tiny_profile)
        self.assertEqual(res_small[0]["_compatibility"], "exceeds")

        with patch.object(hf_search, "_get", return_value=fake_item):
            files = hf_search.get_model_files("bartowski/Qwen3-3B-GGUF")
        self.assertEqual([f["filename"] for f in files], ["m-Q4_K_M.gguf", "m-Q8_0.gguf"])
        self.assertEqual(hf_search.get_model_files("../bad"), [])


if __name__ == "__main__":
    unittest.main()
