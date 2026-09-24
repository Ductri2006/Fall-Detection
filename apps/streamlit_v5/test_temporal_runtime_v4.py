import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from temporal_runtime_v4 import TemporalV4Runtime


class TemporalRuntimeTests(unittest.TestCase):
    def test_empty_pose_is_explicit(self):
        runtime = TemporalV4Runtime.__new__(TemporalV4Runtime)
        self.assertEqual(runtime.predict([], "a"*64)["status"], "no_pose_samples")

    @unittest.skipUnless(all(os.environ.get(name) for name in
                             ("V4_V1_CHECKPOINT", "V4_V3_CHECKPOINT", "V4_MODEL_DIR")),
                         "V4 private checkpoint bundle is not configured")
    def test_exact_v4_bundle_loads(self):
        runtime = TemporalV4Runtime()
        self.assertEqual(runtime.selection["selected"]["recipe"]["alpha"], .5)
        self.assertEqual(runtime.policy["consecutive_windows"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
