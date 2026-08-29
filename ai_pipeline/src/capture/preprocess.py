"""Frame preprocessing shared by offline and real-time AI pipelines."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal


ColorSpace = Literal["bgr", "rgb"]


@dataclass(frozen=True)
class PreprocessMetadata:
    """Geometry needed to map model coordinates back to the source frame."""

    original_width: int
    original_height: int
    output_width: int
    output_height: int
    scale: float
    pad_left: int
    pad_top: int
    resized_width: int
    resized_height: int
    color_space: ColorSpace


def preprocess_frame(
    frame: Any,
    *,
    target_width: int,
    target_height: int,
    color_space: ColorSpace = "bgr",
    pad_value: int = 114,
) -> tuple[Any, PreprocessMetadata]:
    """Letterbox a BGR camera frame without distorting its aspect ratio."""

    if frame is None or not hasattr(frame, "shape"):
        raise ValueError("Frame must be a NumPy-compatible image")
    if len(frame.shape) != 3 or frame.shape[2] != 3:
        raise ValueError("Frame must have shape (height, width, 3)")
    if target_width <= 0 or target_height <= 0:
        raise ValueError("Target dimensions must be greater than zero")
    if color_space not in ("bgr", "rgb"):
        raise ValueError("color_space must be 'bgr' or 'rgb'")
    if not 0 <= pad_value <= 255:
        raise ValueError("pad_value must be between 0 and 255")

    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError(
            "OpenCV chưa được cài; hãy cài ai_pipeline/requirements.txt"
        ) from exc

    original_height, original_width = frame.shape[:2]
    if original_width <= 0 or original_height <= 0:
        raise ValueError("Frame dimensions must be greater than zero")

    scale = min(
        target_width / original_width,
        target_height / original_height,
    )
    resized_width = max(1, min(target_width, round(original_width * scale)))
    resized_height = max(
        1,
        min(target_height, round(original_height * scale)),
    )
    interpolation = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
    resized = cv2.resize(
        frame,
        (resized_width, resized_height),
        interpolation=interpolation,
    )

    horizontal_padding = target_width - resized_width
    vertical_padding = target_height - resized_height
    pad_left = horizontal_padding // 2
    pad_right = horizontal_padding - pad_left
    pad_top = vertical_padding // 2
    pad_bottom = vertical_padding - pad_top
    output = cv2.copyMakeBorder(
        resized,
        pad_top,
        pad_bottom,
        pad_left,
        pad_right,
        cv2.BORDER_CONSTANT,
        value=(pad_value, pad_value, pad_value),
    )

    if color_space == "rgb":
        output = cv2.cvtColor(output, cv2.COLOR_BGR2RGB)

    metadata = PreprocessMetadata(
        original_width=original_width,
        original_height=original_height,
        output_width=target_width,
        output_height=target_height,
        scale=scale,
        pad_left=pad_left,
        pad_top=pad_top,
        resized_width=resized_width,
        resized_height=resized_height,
        color_space=color_space,
    )
    return output, metadata
