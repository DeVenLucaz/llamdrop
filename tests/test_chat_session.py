"""
Tests for modules/chat.py, modules/prompts.py, and modules/inference.py
"""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "modules")))

import chat
import inference
import prompts


class TestChatSessionAndPrompts(unittest.TestCase):
    def test_session_save_load_and_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(chat, "SESSIONS_DIR", tmp):
                history = [
                    {"role": "user", "content": "Hi"},
                    {"role": "assistant", "content": "Hello!"},
                ]
                saved_path = chat.save_session("s1", "qwen3.gguf", history)
                self.assertTrue(os.path.exists(saved_path))

                # Corrupt file should be skipped gracefully by list_sessions
                with open(os.path.join(tmp, "bad.json"), "w", encoding="utf-8") as f:
                    f.write("{corrupt")

                sessions = chat.list_sessions()
                self.assertEqual(len(sessions), 1)
                self.assertEqual(sessions[0]["model"], "qwen3.gguf")
                self.assertEqual(sessions[0]["turns"], 2)

                model_name, loaded_hist = chat.load_session(saved_path)
                self.assertEqual(model_name, "qwen3.gguf")
                self.assertEqual(loaded_hist, history)

                bad_model, bad_hist = chat.load_session(os.path.join(tmp, "bad.json"))
                self.assertIsNone(bad_model)
                self.assertEqual(bad_hist, [])

    def test_trim_history_preserves_anchor_and_tail(self):
        history = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"} for i in range(8)]
        trimmed, removed = chat.trim_history(history, keep_turns=4)
        self.assertEqual(removed, 4)
        self.assertEqual([m["content"] for m in trimmed], ["m0", "m1", "m6", "m7"])

    def test_should_trim_and_ram_status_line(self):
        self.assertEqual(chat.should_trim(0.5), "critical")
        self.assertEqual(chat.should_trim(1.1), "warn")
        self.assertIsNone(chat.should_trim(2.5))
        self.assertIn("CRITICAL", chat.ram_status_line(0.5))
        self.assertIn("LOW", chat.ram_status_line(1.2))
        self.assertNotIn("LOW", chat.ram_status_line(3.0))

    def test_gemma_phi3_and_incremental_turns(self):
        history = [{"role": "user", "content": "Question"}]
        gemma = prompts._build_prompt(history, "Sys", "gemma")
        self.assertIn("<start_of_turn>user\nSys\n\nQuestion<end_of_turn>", gemma)
        self.assertTrue(gemma.endswith("<start_of_turn>model"))

        phi3 = prompts._build_prompt(history, "Sys", "phi3")
        self.assertIn("<|system|>\nSys<|end|>", phi3)
        self.assertIn("<|user|>\nQuestion<|end|>", phi3)

        self.assertIn("Hello", prompts._build_turn("Hello", "llama3"))
        self.assertEqual(prompts._build_assistant_turn("Done", "llama3"), "Done<|eot_id|>")

    def test_extract_response_without_marker_strips_noise_and_meta(self):
        raw = "llama_model_loader: loaded\nActual answer line\n[ Prompt: 10 t/s ]\nExtra trailing"
        self.assertEqual(prompts._extract_response(raw), "Actual answer line")

    def test_strip_interactive_flags(self):
        cmd = ["llama-cli", "-m", "m.gguf", "-i", "-n", "128", "--color"]
        self.assertEqual(inference._strip_interactive_flags(cmd), ["llama-cli", "-m", "m.gguf"])


if __name__ == "__main__":
    unittest.main()
