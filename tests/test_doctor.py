"""
Tests for modules/doctor.py and modules/doctor_checks.py
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "modules")))

import doctor
import doctor_checks


class TestDoctor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = self.tmp.name
        self.models_dir = os.path.join(self.base, "models")
        self.sessions_dir = os.path.join(self.base, "sessions")
        self.bin_dir = os.path.join(self.base, "bin")
        self.models_json = os.path.join(self.base, "models.json")
        self.patches = [
            patch.object(doctor, "LLAMDROP_DIR", self.base),
            patch.object(doctor, "MODELS_DIR", self.models_dir),
            patch.object(doctor, "SESSIONS_DIR", self.sessions_dir),
            patch.object(doctor, "BIN_DIR", self.bin_dir),
            patch.object(doctor, "MODELS_JSON", self.models_json),
            patch.object(doctor_checks, "LLAMDROP_DIR", self.base),
            patch.object(doctor_checks, "MODELS_DIR", self.models_dir),
            patch.object(doctor_checks, "SESSIONS_DIR", self.sessions_dir),
            patch.object(doctor_checks, "BIN_DIR", self.bin_dir),
            patch.object(doctor_checks, "MODELS_JSON", self.models_json),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_check_directories_creates_and_verifies_writable(self):
        with redirect_stdout(io.StringIO()):
            self.assertTrue(doctor.check_directories())
        self.assertTrue(os.path.isdir(self.models_dir))
        self.assertTrue(os.path.isdir(self.sessions_dir))
        self.assertTrue(os.path.isdir(self.bin_dir))

    def test_check_models_json(self):
        with redirect_stdout(io.StringIO()):
            self.assertFalse(doctor.check_models_json())

        with open(self.models_json, "w", encoding="utf-8") as f:
            json.dump({"version": "1.0", "models": [{"id": "m1"}]}, f)
        with redirect_stdout(io.StringIO()):
            self.assertTrue(doctor.check_models_json())

        with open(self.models_json, "w", encoding="utf-8") as f:
            f.write("{broken")
        with redirect_stdout(io.StringIO()):
            self.assertFalse(doctor.check_models_json())

    def test_check_config_validation(self):
        with redirect_stdout(io.StringIO()):
            self.assertTrue(doctor.check_config())

        cfg_path = os.path.join(self.base, "config.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump({"threads": 4, "temperature": 0.6}, f)
        with redirect_stdout(io.StringIO()):
            self.assertTrue(doctor.check_config())

        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump({"threads": 999}, f)
        with redirect_stdout(io.StringIO()):
            self.assertFalse(doctor.check_config())

    def test_partial_downloads_detection_and_cleanup(self):
        os.makedirs(self.models_dir, exist_ok=True)
        partial = os.path.join(self.models_dir, "half.gguf")
        full = os.path.join(self.models_dir, "complete.gguf")
        with open(partial, "wb") as f:
            f.write(b"123")
        with open(full, "wb") as f:
            f.truncate(55 * 1024 * 1024)

        with redirect_stdout(io.StringIO()):
            self.assertFalse(doctor.check_partial_downloads())
            doctor.cleanup_partial_downloads(interactive=False)
            self.assertTrue(doctor.check_partial_downloads())

        self.assertFalse(os.path.exists(partial))
        self.assertTrue(os.path.exists(full))

    def test_check_python(self):
        with redirect_stdout(io.StringIO()):
            self.assertTrue(doctor.check_python())


if __name__ == "__main__":
    unittest.main()
