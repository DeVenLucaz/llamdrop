"""
Tests for release-pinned updates and installer behavior.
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

import doctor
import doctor_checks
import updater


class TestUpdaterReleasePinning(unittest.TestCase):
    def test_is_valid_release_tag_and_build_url(self):
        self.assertTrue(updater.is_valid_release_tag("v0.10.3"))
        self.assertTrue(updater.is_valid_release_tag("v0.10.4"))
        self.assertTrue(updater.is_valid_release_tag("v1.0.0-rc1"))

        for bad in ("", None, "main", "master", "latest", "../main", "v0.10/foo", "bad tag"):
            self.assertFalse(updater.is_valid_release_tag(bad), f"Expected invalid tag: {bad!r}")
            with self.assertRaises(ValueError):
                updater.build_release_raw_url(bad)

        self.assertEqual(
            updater.build_release_raw_url("v0.10.4"),
            "https://raw.githubusercontent.com/DeVenLucaz/llamdrop/v0.10.4",
        )
        self.assertNotIn("/main", updater.GITHUB_RAW)

    def test_get_latest_release_tag_from_redirect(self):
        resp = MagicMock()
        resp.geturl.return_value = "https://github.com/DeVenLucaz/llamdrop/releases/tag/v0.10.4"
        resp.__enter__.return_value = resp
        resp.__exit__.return_value = False

        with patch.object(updater.urllib.request, "urlopen", return_value=resp) as mock_open:
            tag = updater.get_latest_release_tag()

        self.assertEqual(tag, "v0.10.4")
        req = mock_open.call_args[0][0]
        self.assertEqual(req.full_url, updater.RELEASES_LATEST_URL)
        self.assertEqual(req.get_method(), "HEAD")

    def test_get_latest_release_tag_api_fallback_and_failure(self):
        with patch.object(updater.urllib.request, "urlopen", side_effect=urllib.error.URLError("offline")):
            with patch.object(updater, "_fetch_text", return_value=json.dumps({"tag_name": "v0.10.4"})):
                self.assertEqual(updater.get_latest_release_tag(), "v0.10.4")

            with patch.object(updater, "_fetch_text", return_value=json.dumps({"tag_name": "main"})):
                self.assertIsNone(updater.get_latest_release_tag())

            with patch.object(updater, "_fetch_text", return_value=None):
                self.assertIsNone(updater.get_latest_release_tag())

    def test_check_app_version_uses_release_tag_not_main(self):
        seen_urls = []

        def fake_fetch(url, timeout=15, retries=3):
            seen_urls.append(url)
            return 'VERSION = "0.10.4"\n'

        with patch.object(updater, "get_latest_release_tag", return_value="v0.10.4"):
            with patch.object(updater, "_fetch_text_with_retry", side_effect=fake_fetch):
                latest, is_newer = updater.check_app_version("0.10.3")

        self.assertEqual(latest, "0.10.4")
        self.assertTrue(is_newer)
        self.assertEqual(seen_urls, ["https://raw.githubusercontent.com/DeVenLucaz/llamdrop/v0.10.4/llamdrop.py"])

    def test_check_catalog_update_uses_release_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            models_path = os.path.join(tmp, "models.json")
            cache_path = os.path.join(tmp, ".update_check")
            with open(models_path, "w", encoding="utf-8") as f:
                json.dump({"version": "0.10.0", "models": []}, f)

            seen_urls = []

            def fake_fetch(url, timeout=10):
                seen_urls.append(url)
                return json.dumps({"version": "0.10.4", "models": [{"id": "m1"}]})

            with patch.object(updater, "LLAMDROP_DIR", tmp), \
                 patch.object(updater, "LOCAL_MODELS", models_path), \
                 patch.object(updater, "UPDATE_CACHE", cache_path), \
                 patch.object(updater, "get_latest_release_tag", return_value="v0.10.4"), \
                 patch.object(updater, "_fetch_text", side_effect=fake_fetch):
                status = updater.check_catalog_update()

            self.assertEqual(status, "updated")
            self.assertEqual(
                seen_urls,
                ["https://raw.githubusercontent.com/DeVenLucaz/llamdrop/v0.10.4/models.json"],
            )
            with open(models_path, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["version"], "0.10.4")

    def test_run_self_update_downloads_release_files_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache_path = os.path.join(tmp, ".update_check")
            fetched_urls = []

            def fake_fetch_retry(url, timeout=15, retries=3):
                fetched_urls.append(url)
                if url.endswith("/llamdrop.py"):
                    return 'VERSION = "0.10.4"\nprint("ok")\n'
                if url.endswith("/modules/logger.py"):
                    return "# logger\n"
                return None

            files_map = {
                "llamdrop.py": "llamdrop.py",
                "modules/logger.py": "modules/logger.py",
                "models/protected.gguf": "models/protected.gguf",
            }

            with patch.object(updater, "LLAMDROP_DIR", tmp), \
                 patch.object(updater, "UPDATE_CACHE", cache_path), \
                 patch.object(updater, "UPDATE_FILES", files_map), \
                 patch.object(updater, "_get_install_dir", return_value=tmp), \
                 patch.object(updater, "get_latest_release_tag", return_value="v0.10.4"), \
                 patch.object(updater, "_fetch_text", return_value="## v0.10.4\n- Release pin\n"), \
                 patch.object(updater, "_fetch_text_with_retry", side_effect=fake_fetch_retry), \
                 patch("builtins.input", return_value="y"):
                with redirect_stdout(io.StringIO()):
                    result = updater.run_self_update("0.10.3", verbose=False)

            self.assertEqual(result, "updated")
            self.assertTrue(all("/v0.10.4/" in u and "/main/" not in u for u in fetched_urls))
            self.assertTrue(os.path.exists(os.path.join(tmp, "llamdrop.py")))
            self.assertTrue(os.path.exists(os.path.join(tmp, "modules", "logger.py")))
            self.assertFalse(os.path.exists(os.path.join(tmp, "models", "protected.gguf")))

    def test_doctor_and_install_sh_are_pinned_to_releases(self):
        self.assertIn("/releases/latest", doctor_checks.GITHUB_CHECK)
        self.assertNotIn("/main/", doctor_checks.GITHUB_CHECK)

        with tempfile.TemporaryDirectory() as tmp:
            models_path = os.path.join(tmp, "models.json")
            with patch.object(doctor, "LLAMDROP_DIR", tmp), \
                 patch.object(doctor, "MODELS_JSON", models_path), \
                 patch.object(updater, "get_latest_release_tag", return_value="v0.10.4"), \
                 patch.object(updater, "_fetch_text_with_retry", return_value='{"version": "0.10.4", "models": []}'):
                self.assertTrue(doctor._repair_models_catalog())
            with open(models_path, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["version"], "0.10.4")

        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        install_sh = os.path.join(repo_root, "install.sh")
        proc = subprocess.run(["bash", "-n", install_sh], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

        with open(install_sh, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("raw.githubusercontent.com/DeVenLucaz/llamdrop/main", src)
        self.assertIn("resolve_release_tag", src)

        # Verify resolve_release_tag parses redirect URL and falls back to pinned tag (never main)
        fn_block = src.split("resolve_release_tag() {", 1)[1].split("\n}\n", 1)[0]
        test_script = f"""
LLAMDROP_RELEASES_LATEST="https://github.com/DeVenLucaz/llamdrop/releases/latest"
LLAMDROP_FALLBACK_TAG="v0.10.4"
resolve_release_tag() {{
{fn_block}
}}
curl() {{ echo "https://github.com/DeVenLucaz/llamdrop/releases/tag/v0.10.9"; }}
t1=$(resolve_release_tag)
curl() {{ return 1; }}
wget() {{ return 1; }}
t2=$(resolve_release_tag)
echo "$t1|$t2"
"""
        res = subprocess.run(["bash", "-c", test_script], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), "v0.10.9|v0.10.4")


if __name__ == "__main__":
    unittest.main()
