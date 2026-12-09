"""
Tests for modules/browser.py and repository models.json
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "modules")))

import browser
from specs import DeviceProfile, Tier


class TestBrowser(unittest.TestCase):
    def test_model_visible_for_device(self):
        model = {"min_tier": "low", "max_tier": "mid"}
        self.assertFalse(browser.model_visible_for_device(model, "micro"))
        self.assertTrue(browser.model_visible_for_device(model, "low"))
        self.assertTrue(browser.model_visible_for_device(model, "mid"))
        self.assertFalse(browser.model_visible_for_device(model, "high"))

    def test_load_repo_models_json(self):
        repo_json = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "models.json"))
        models = browser.load_models(repo_json)
        self.assertGreater(len(models), 0)
        for m in models:
            self.assertIn("id", m)
            self.assertIn("variants", m)

    def test_filter_models_for_device(self):
        catalog = [
            {
                "id": "small",
                "min_tier": "micro",
                "max_tier": "high",
                "variants": {
                    "Q4_K_M": {"min_ram_gb": 1.2},
                    "Q8_0": {"min_ram_gb": 2.4},
                },
            },
            {
                "id": "huge",
                "min_tier": "high",
                "max_tier": "high",
                "variants": {
                    "Q4_K_M": {"min_ram_gb": 18.0},
                },
            },
        ]
        profile = DeviceProfile(ram_effective_gb=4.0, tier=Tier.LOW)
        filtered = browser.filter_models_for_device(catalog, profile, show_unsupported=False)
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["id"], "small")
        self.assertEqual(filtered[0]["_best_variant_key"], "Q8_0")
        self.assertEqual(filtered[0]["_compatibility"], "excellent")

        tight_profile = DeviceProfile(ram_effective_gb=3.2, tier=Tier.LOW)
        tight_filtered = browser.filter_models_for_device(catalog, tight_profile, show_unsupported=False)
        self.assertEqual(tight_filtered[0]["_compatibility"], "good")

        all_shown = browser.filter_models_for_device(catalog, profile, show_unsupported=True)
        self.assertEqual(len(all_shown), 2)
        self.assertEqual(all_shown[1]["_compatibility"], "exceeds")


if __name__ == "__main__":
    unittest.main()
