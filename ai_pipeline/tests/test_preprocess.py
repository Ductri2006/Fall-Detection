from __future__ import annotations

import unittest

import numpy as np

from ai_pipeline.src.capture.preprocess import preprocess_frame


class PreprocessFrameTest(unittest.TestCase):
    def test_letterbox_preserves_full_hd_aspect_ratio(self) -> None:
        frame = np.zeros((1080, 1920, 3), dtype=np.uint8)

        output, metadata = preprocess_frame(
            frame,
            target_width=640,
            target_height=640,
        )

        self.assertEqual((640, 640, 3), output.shape)
        self.assertEqual(640, metadata.resized_width)
        self.assertEqual(360, metadata.resized_height)
        self.assertEqual(0, metadata.pad_left)
        self.assertEqual(140, metadata.pad_top)
        self.assertAlmostEqual(1 / 3, metadata.scale)

    def test_can_convert_bgr_to_rgb(self) -> None:
        frame = np.array([[[10, 20, 30]]], dtype=np.uint8)

        output, metadata = preprocess_frame(
            frame,
            target_width=1,
            target_height=1,
            color_space="rgb",
        )

        self.assertEqual([30, 20, 10], output[0, 0].tolist())
        self.assertEqual("rgb", metadata.color_space)

    def test_rejects_invalid_target_size(self) -> None:
        frame = np.zeros((2, 2, 3), dtype=np.uint8)

        with self.assertRaises(ValueError):
            preprocess_frame(frame, target_width=0, target_height=640)


if __name__ == "__main__":
    unittest.main()
