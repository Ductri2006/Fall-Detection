"""Frozen, frame-only YOLO inference contract. No camera or alert side effects."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path


@dataclass(frozen=True)
class InferenceConfig:
    checkpoint_sha256: str
    confidence: float
    imgsz: int = 640
    nms_iou: float = .7
    max_det: int = 300
    rect: bool = True
    half: bool = True
    agnostic_nms: bool = False
    seed: int = 42
    preprocessing: str = 'predict_default'

    def validate(self):
        if len(self.checkpoint_sha256) != 64 or any(c not in '0123456789abcdef' for c in self.checkpoint_sha256):
            raise ValueError('Requires a lowercase SHA256 of the verified checkpoint')
        for value in (self.confidence, self.nms_iou):
            if isinstance(value, bool) or not math.isfinite(value) or not 0 < value < 1:
                raise ValueError('Confidence/NMS IoU must be finite and between 0 and 1')
        if type(self.imgsz) is not int or self.imgsz <= 0 or self.imgsz % 32:
            raise ValueError('imgsz must be a positive multiple of 32')
        if type(self.max_det) is not int or not 1 <= self.max_det <= 300:
            raise ValueError('max_det must be 1..300')
        if any(type(v) is not bool for v in (self.rect, self.half, self.agnostic_nms)):
            raise ValueError('Boolean options must be actual booleans')
        if type(self.seed) is not int or self.seed < 0:
            raise ValueError('seed must be a nonnegative integer')
        if self.preprocessing not in ('predict_default', 'validation_aligned'):
            raise ValueError('Unknown preprocessing contract')

    @classmethod
    def from_file(cls, path):
        document = json.loads(Path(path).read_text(encoding='utf-8'))
        if document.get('schema') != 'fall_detection_inference_v1':
            raise ValueError('Unsupported inference config schema')
        config = cls(**document['inference'])
        config.validate()
        return config


@dataclass(frozen=True)
class Detection:
    bbox_xyxy: tuple[float, float, float, float]
    confidence: float
    class_id: int
    label: str


def validate_bgr_frame(frame):
    import numpy as np
    if not isinstance(frame, np.ndarray) or frame.dtype != np.uint8:
        raise ValueError('Input must be an original uint8 BGR NumPy frame')
    if frame.ndim != 3 or frame.shape[2] != 3 or min(frame.shape[:2]) <= 0:
        raise ValueError('Input must have nonempty H x W x 3 shape')


def parse_detections(rows, width, height):
    output = []
    for row in rows:
        if len(row) != 6 or not all(math.isfinite(v) for v in row):
            raise ValueError('Invalid model output')
        x1, y1, x2, y2, score, label = row
        if (label not in (0, 1) or not 0 <= score <= 1
                or not 0 <= x1 <= x2 <= width or not 0 <= y1 <= y2 <= height):
            raise ValueError('Model output violates original-frame coordinate/class contract')
        output.append(Detection(tuple(row[:4]), score, int(label), ('nofall', 'fall')[int(label)]))
    return tuple(output)


class FrameDetector:
    """One original BGR frame in; zero or more boxes in original coordinates out.

    Let the predictor letterbox ONCE. Do not pass an already resized/letterboxed
    640x640 frame expecting coordinates for the original camera image. A fall box
    is not an event. Tracking/pose/temporal confirmation are separate stages.
    """
    def __init__(self, checkpoint, config: InferenceConfig, *, runtime_dir, device='0'):
        config.validate()
        if config.half and str(device).lower() == 'cpu':
            raise ValueError('FP16 CUDA profile cannot silently fall back to CPU')
        checkpoint = Path(checkpoint).resolve(strict=True)
        with checkpoint.open('rb') as stream:
            actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        if actual != config.checkpoint_sha256:
            raise ValueError('Checkpoint does not match the frozen inference profile')
        runtime = Path(runtime_dir).resolve()
        runtime.mkdir(parents=True, exist_ok=False)
        try:
            from .baseline_train import initialize_runtime
        except ImportError:
            from ai_pipeline.src.detection.baseline_train import initialize_runtime
        torch, _ = initialize_runtime(runtime, device, {})
        import torchvision  # Fixed NMS backend; tie behavior must match validation.
        from ultralytics.models.yolo.detect import DetectionPredictor
        from ultralytics.utils.torch_utils import init_seeds
        init_seeds(config.seed, deterministic=True)
        self.config = config
        if config.preprocessing == 'validation_aligned':
            try:
                from .aligned_predictor import predictor_class
            except ImportError:
                from aligned_predictor import predictor_class
            DetectionPredictor = predictor_class()
        self.predictor = DetectionPredictor(overrides=dict(model=str(checkpoint), task='detect', mode='predict',
            device=device, imgsz=config.imgsz, conf=config.confidence, iou=config.nms_iou,
            max_det=config.max_det, rect=config.rect, half=config.half, agnostic_nms=config.agnostic_nms,
            batch=1, workers=0, seed=config.seed, deterministic=True, compile=False,
            augment=False, verbose=False, save=False, save_txt=False, save_conf=False, show=False,
            project=str(runtime), name='frame_detector'))

    def predict(self, frame):
        validate_bgr_frame(frame)
        result = self.predictor(source=frame, stream=False)[0]
        if result.names != {0: 'nofall', 1: 'fall'}:
            raise ValueError('Checkpoint class names differ from frozen contract')
        height, width = frame.shape[:2]
        detections = parse_detections(result.boxes.data.float().cpu().tolist(), width, height)
        return {'width': width, 'height': height, 'detections': detections,
                'speed_ms': dict(result.speed)}
