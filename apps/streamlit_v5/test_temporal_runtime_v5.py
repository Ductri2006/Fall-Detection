import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from temporal_runtime_v5 import TemporalV5Runtime


class TemporalV5RuntimeTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("V5_MODEL_DIR"),
                         "V5 private checkpoint bundle is not configured")
    def test_deployment_load_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "failed the operational"):
            TemporalV5Runtime()

    @unittest.skipUnless(os.environ.get("V5_MODEL_DIR"),
                         "V5 private checkpoint bundle is not configured")
    def test_verified_experimental_bundle_loads(self):
        runtime = TemporalV5Runtime(allow_experimental=True)
        self.assertEqual(len(runtime.models), 3)
        self.assertEqual(runtime.policy["consecutive_windows"], 3)
        empty = runtime.predict([], "a" * 64)
        self.assertEqual(empty["status"], "no_pose_samples")
        self.assertTrue(empty["experimental_only"])


if __name__ == "__main__":
    unittest.main()
