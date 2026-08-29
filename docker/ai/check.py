import importlib
import os

import torch


MODULES = (
    "cv2",
    "datasets",
    "huggingface_hub",
    "mediapipe",
    "numpy",
    "pandas",
    "supervision",
    "torchvision",
    "ultralytics",
)

for module_name in MODULES:
    importlib.import_module(module_name)

expect_cuda = os.environ.get("EXPECT_CUDA", "0") == "1"
cuda_available = torch.cuda.is_available()
print(f"torch={torch.__version__}")
print(f"cuda_available={cuda_available}")

if cuda_available != expect_cuda:
    raise SystemExit(
        f"CUDA expectation mismatch: expected {expect_cuda}, got {cuda_available}"
    )

if cuda_available:
    print(f"gpu={torch.cuda.get_device_name(0)}")
