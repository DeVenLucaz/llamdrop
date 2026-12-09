"""
Tests for filecontext, benchmarks, specs runtime flags, and logger.
"""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "modules")))

import benchmarks
import filecontext
import logger
import specs
from specs import DeviceProfile, Platform, Tier


class TestFileContextAndMisc(unittest.TestCase):
    def test_filecontext_load_truncate_and_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            txt_path = os.path.join(tmp, "notes.txt")
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write("Line one\n" * 200)

            content, err = filecontext.load_file(txt_path)
            self.assertIsNone(err)
            self.assertIn("Line one", content)

            missing, err_missing = filecontext.load_file(os.path.join(tmp, "nope.txt"))
            self.assertIsNone(missing)
            self.assertIn("File not found", err_missing)

            truncated, was_trunc, _ = filecontext.truncate_to_context(content, ctx_size=50, label="notes")
            self.assertTrue(was_trunc)
            self.assertIn("truncated", truncated)

            prompt = filecontext.build_file_system_prompt("Base prompt", "body", txt_path)
            self.assertIn("---BEGIN FILE CONTENT---", prompt)
            self.assertIn("notes.txt", prompt)

    def test_benchmarks_parse_and_record(self):
        old_out = "[ Prompt: 129.7 t/s | Generation: 71.5 t/s ]"
        self.assertEqual(benchmarks.parse_tps_from_output(old_out), (71.5, 129.7))

        new_out = (
            "llama_print_timings: prompt eval time = 10 ms / 5 runs ( 2 ms per token, 250.0 tokens per second)\n"
            "llama_print_timings: eval time = 20 ms / 2 runs ( 10 ms per token, 45.2 tokens per second)"
        )
        self.assertEqual(benchmarks.parse_tps_from_output(new_out), (45.2, 250.0))

        with tempfile.TemporaryDirectory() as tmp:
            bfile = os.path.join(tmp, "benchmarks.json")
            with patch.object(benchmarks, "LLAMDROP_DIR", tmp), patch.object(benchmarks, "BENCHMARKS_FILE", bfile):
                benchmarks.record_benchmark("/tmp/demo.gguf", 50.0, 100.0)
                benchmarks.record_benchmark("/tmp/demo.gguf", 70.0, 120.0)
                entry = benchmarks.get_benchmark("demo.gguf")
                self.assertEqual(entry["runs"], 2)
                self.assertEqual(entry["gen_tps"], 60.0)
                self.assertEqual(benchmarks.format_score("demo.gguf"), "⚡60t/s")

    def test_specs_runtime_flags_and_iq_quant_override(self):
        dp = DeviceProfile(
            platform=Platform.LINUX,
            ram_total_gb=16.0,
            tier=Tier.HIGH,
            threads=8,
            ctx_size=4096,
            batch_size=512,
            gpu_layers=999,
            use_mmap=True,
            use_flash_attn=True,
            use_mlock=True,
        )
        flags = specs.build_runtime_flags(dp, "/models/qwen-IQ3_M.gguf")
        self.assertEqual(flags["--n-gpu-layers"], 0)
        self.assertIn("_iq_quant_note", flags)
        self.assertTrue(flags["--flash-attn"])
        self.assertTrue(flags["--mlock"])

        card = specs.format_device_profile(dp)
        self.assertIn("DEVICE PROFILE", card)
        recs = specs.format_model_recommendations(dp)
        self.assertIn("Recommended models", recs)

    def test_logger_returns_namespaced_logger(self):
        with patch.dict(os.environ, {"LLAMDROP_DISABLE_FILE_LOG": "1"}):
            log = logger.get_logger("modules.config")
            self.assertEqual(log.name, "llamdrop.config")

    def test_lookup_prompt_format_from_dict_and_repo_json(self):
        import tui_menu

        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        models_json_path = os.path.join(repo_root, "models.json")
        # Dict lookup
        sample = {"models": [{"prompt_format": "llama3", "variants": {"Q4_K_M": {"filename": "test.gguf"}}}]}
        self.assertEqual(tui_menu._lookup_prompt_format(sample, "test.gguf"), "llama3")
        # File path lookup against repo models.json
        self.assertEqual(tui_menu._lookup_prompt_format(models_json_path, "nonexistent.gguf"), "chatml")

    def test_updater_and_install_cover_all_modules(self):
        import glob
        import updater

        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        on_disk = {
            os.path.relpath(p, repo_root).replace(os.sep, "/")
            for p in glob.glob(os.path.join(repo_root, "modules", "*.py"))
            + glob.glob(os.path.join(repo_root, "modules", "backends", "*.py"))
        }
        missing_in_updater = on_disk - set(updater.UPDATE_FILES.keys())
        self.assertEqual(missing_in_updater, set())

        with open(os.path.join(repo_root, "install.sh"), encoding="utf-8") as f:
            install_src = f.read()
        for rel in on_disk:
            fname = os.path.basename(rel)
            self.assertIn(fname, install_src, f"{rel} missing from install.sh")


if __name__ == "__main__":
    unittest.main()
