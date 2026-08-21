import importlib.util
import os


def test_pytorch_runtime_matches_requested_profile() -> None:
    torch_spec = importlib.util.find_spec("torch")
    assert torch_spec is not None, "PyTorch must be installed in the runtime image"

    import torch

    expect_cuda = os.environ.get("EXPECT_CUDA", "0") == "1"

    assert torch.__version__.startswith("2.7.1")
    assert torch.cuda.is_available() is expect_cuda
