"""Validation-aligned batch-one geometry for pinned Ultralytics 8.3.200.

Matches the validation image transform for homogeneous aspect-ratio batches:
resize the long side to imgsz with ceil/INTER_LINEAR, then stride padding +0.5.
Bounding boxes are inverted using the exact x/y resize factors, not a guessed
gain from the padded tensor dimensions. No labels are used during inference.
"""
from __future__ import annotations
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class FrameGeometry:
    original_height: int
    original_width: int
    resized_height: int
    resized_width: int
    target_height: int
    target_width: int
    pad_top: int
    pad_left: int


def validation_geometry(height, width, imgsz=640, stride=32):
    if any(type(v) is not int or v <= 0 for v in (height, width, imgsz, stride)) or imgsz % stride:
        raise ValueError('Invalid dimensions/stride')
    ratio=imgsz/max(height,width)
    rh=min(math.ceil(height*ratio),imgsz); rw=min(math.ceil(width*ratio),imgsz)
    th=math.ceil((height/max(height,width))*imgsz/stride+.5)*stride
    tw=math.ceil((width/max(height,width))*imgsz/stride+.5)*stride
    return FrameGeometry(height,width,rh,rw,th,tw,round((th-rh)/2-.1),round((tw-rw)/2-.1))


def aligned_letterbox(frame, imgsz=640, stride=32):
    import cv2
    import numpy as np
    if not isinstance(frame,np.ndarray) or frame.dtype!=np.uint8 or frame.ndim!=3 or frame.shape[2]!=3:
        raise ValueError('Expected uint8 BGR HWC frame')
    geometry=validation_geometry(*frame.shape[:2],imgsz,stride)
    resized=frame
    if frame.shape[:2] != (geometry.resized_height,geometry.resized_width):
        resized=cv2.resize(frame,(geometry.resized_width,geometry.resized_height),interpolation=cv2.INTER_LINEAR)
    padded=cv2.copyMakeBorder(resized,geometry.pad_top,geometry.target_height-geometry.resized_height-geometry.pad_top,
        geometry.pad_left,geometry.target_width-geometry.resized_width-geometry.pad_left,cv2.BORDER_CONSTANT,value=(114,114,114))
    return padded,geometry


def invert_boxes(boxes, geometry):
    """New float32 tensor, independent x/y gains; source boxes are not mutated."""
    mapped=boxes.float().clone()
    mapped[:,[0,2]]=(mapped[:,[0,2]]-geometry.pad_left)/(geometry.resized_width/geometry.original_width)
    mapped[:,[1,3]]=(mapped[:,[1,3]]-geometry.pad_top)/(geometry.resized_height/geometry.original_height)
    mapped[:,[0,2]]=mapped[:,[0,2]].clamp(0,geometry.original_width)
    mapped[:,[1,3]]=mapped[:,[1,3]].clamp(0,geometry.original_height)
    return mapped


def predictor_class():
    # Lazy imports let config and geometry tests run without loading a model.
    from ultralytics.models.yolo.detect import DetectionPredictor
    from ultralytics.engine.results import Results
    class ValidationAlignedPredictor(DetectionPredictor):
        def pre_transform(self, images):
            if len(images)!=1:
                raise ValueError('Validation-aligned inference contract is batch one')
            frame,self.geometry=aligned_letterbox(images[0],self.args.imgsz,int(self.model.stride))
            return [frame]

        def construct_result(self, pred, img, orig_img, img_path):
            mapped=pred.float().clone()
            mapped[:,:4]=invert_boxes(pred[:,:4],self.geometry)
            return Results(orig_img,path=img_path,names=self.model.names,boxes=mapped[:,:6])
    return ValidationAlignedPredictor
