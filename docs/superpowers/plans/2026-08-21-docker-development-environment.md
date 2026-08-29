# Docker Development Environment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cai Docker Desktop va cung cap moi truong Docker Compose co phien ban co dinh cho Flutter checks, AI CPU, AI GPU va GitHub pull-request checks.

**Architecture:** Repository co mot `compose.yaml` voi ba service tach biet: Flutter build/check, Python CPU va Python GPU theo profile. Flutter UI tiep tuc chay tren Android emulator cua Windows; container Flutter chi analyze, test va build APK. AI CPU la duong mac dinh cho moi may/CI, con AI GPU dung PyTorch CUDA 12.6 va `gpus: all` tren may NVIDIA.

**Tech Stack:** Docker Desktop with WSL 2, Docker Compose, Flutter 3.44.8, Dart 3.12.2, Android SDK, Python 3.11, PyTorch 2.7.1, CUDA 12.6, GitHub Actions.

---

## File Map

- Create `.dockerignore`: giu build context nho va khong dua secret/data/model vao image.
- Create `compose.yaml`: entrypoint chung cho `flutter-check`, `ai-cpu`, `ai-gpu`.
- Create `docker/flutter/Dockerfile`: image Flutter/Android SDK pin 3.44.8.
- Create `docker/flutter/check.sh`: mot script chung cho local va CI.
- Create `docker/ai/Dockerfile`: multi-target image Python CPU/GPU.
- Create `docker/ai/requirements-gpu.txt`: dependency GPU pin CUDA 12.6.
- Create `docker/ai/check.py`: import smoke check va CUDA assertion.
- Create `ai_pipeline/tests/test_environment.py`: pytest smoke test toi thieu cho ca CPU/GPU.
- Create `.github/workflows/docker-checks.yml`: Docker checks khi push/pull request.
- Modify `README.md`: them onboarding va lenh Docker; bao toan noi dung chua commit hien co.
- Modify `docs/superpowers/specs/2026-08-20-docker-development-environment-design.md`: sua chi tiet pip cache thanh BuildKit cache de khop cach Docker build dependency.

## Task 1: Install and Verify Docker Desktop

**Files:** None; this task changes the Windows development machine only.

- [ ] **Step 1: Capture the pre-install state**

Run:

```powershell
Get-Command docker -ErrorAction SilentlyContinue
winget list --id Docker.DockerDesktop --exact --accept-source-agreements
wsl --status
wsl --list --verbose
```

Expected: Docker is absent; WSL default version is 2 and Ubuntu-22.04 is version 2.

- [ ] **Step 2: Install Docker Desktop**

Run:

```powershell
winget install --exact --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements
```

Expected: winget reports a successful install. If Windows displays a UAC prompt, approve the Docker Desktop installer. Reboot only if the installer explicitly requires it.

- [ ] **Step 3: Start Docker Desktop**

Run:

```powershell
Start-Process -FilePath 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
```

Expected: Docker Desktop opens and completes initial WSL 2 engine startup. Accept the Docker terms if the first-run UI requests it.

- [ ] **Step 4: Wait for the engine and verify CLI/Compose**

Run repeatedly until it succeeds:

```powershell
docker version
docker compose version
docker info --format 'Server={{.ServerVersion}} OS={{.OperatingSystem}}'
```

Expected: client and server versions are printed, Compose v2 is available, and the server is Docker Desktop Linux.

- [ ] **Step 5: Verify a disposable container**

Run:

```powershell
docker run --rm hello-world
```

Expected: output contains `Hello from Docker!` and exit code is 0.

## Task 2: Add Flutter Container Check

**Files:**
- Create: `docker/flutter/Dockerfile`
- Create: `docker/flutter/check.sh`

- [ ] **Step 1: Create the Flutter check script**

Create `docker/flutter/check.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

cd /workspace

flutter --version
flutter pub get --enforce-lockfile
flutter analyze
flutter test
flutter build apk --debug
```

- [ ] **Step 2: Create the pinned Flutter image**

Create `docker/flutter/Dockerfile`:

```dockerfile
FROM ghcr.io/cirruslabs/flutter:3.44.8

USER root

ENV PUB_CACHE=/opt/flutter-pub-cache \
    GRADLE_USER_HOME=/opt/gradle-cache

WORKDIR /workspace

COPY docker/flutter/check.sh /usr/local/bin/flutter-check
RUN chmod +x /usr/local/bin/flutter-check \
    && mkdir -p "$PUB_CACHE" "$GRADLE_USER_HOME"

ENTRYPOINT ["/usr/local/bin/flutter-check"]
```

- [ ] **Step 3: Verify shell syntax before Docker is involved**

Run:

```powershell
wsl -d Ubuntu-22.04 -- bash -n /mnt/d/Topic4-NCKH/docker/flutter/check.sh
```

Expected: no output and exit code 0.

- [ ] **Step 4: Commit the Flutter container files**

Run:

```powershell
git add -- docker/flutter/Dockerfile docker/flutter/check.sh
git commit -m "build: add pinned Flutter container checks"
```

Expected: commit contains only the two Flutter container files.

## Task 3: Add CPU/GPU AI Images and Smoke Tests

**Files:**
- Create: `docker/ai/Dockerfile`
- Create: `docker/ai/requirements-gpu.txt`
- Create: `docker/ai/check.py`
- Create: `ai_pipeline/tests/test_environment.py`

- [ ] **Step 1: Write the failing environment test**

Create `ai_pipeline/tests/test_environment.py`:

```python
import os

import torch


def test_pytorch_runtime_matches_requested_profile() -> None:
    expect_cuda = os.environ.get("EXPECT_CUDA", "0") == "1"

    assert torch.__version__.startswith("2.7.1")
    assert torch.cuda.is_available() is expect_cuda
```

- [ ] **Step 2: Run the test in the current CPU environment to establish the baseline**

Run:

```powershell
py -3.11 -m pytest ai_pipeline/tests/test_environment.py -q
```

Expected: PASS if the existing local Python environment has the pinned CPU stack; otherwise FAIL for a missing dependency, proving the Docker environment is needed. Do not change the host Python environment to make this step pass.

- [ ] **Step 3: Add pinned GPU requirements**

Create `docker/ai/requirements-gpu.txt`:

```text
--extra-index-url https://download.pytorch.org/whl/cu126

torch==2.7.1+cu126
torchvision==0.22.1+cu126
ultralytics==8.3.200
mediapipe==0.10.21
datasets==5.0.1
huggingface_hub==1.27.0
supervision==0.30.0
numpy==1.26.4
opencv-python==4.11.0.86
opencv-contrib-python==4.11.0.86
pandas==3.0.5
jupyterlab==4.6.2
ipykernel==7.3.0
pytest==9.1.1
```

- [ ] **Step 4: Add the runtime smoke checker**

Create `docker/ai/check.py`:

```python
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


def main() -> None:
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


if __name__ == "__main__":
    main()
```

- [ ] **Step 5: Add the multi-target AI Dockerfile**

Create `docker/ai/Dockerfile`:

```dockerfile
# syntax=docker/dockerfile:1.7
FROM python:3.11.13-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/opt/huggingface-cache

RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
        ffmpeg \
        libgl1 \
        libglib2.0-0 \
        libsm6 \
        libxext6 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace

FROM base AS cpu
COPY ai_pipeline/requirements.txt /tmp/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --requirement /tmp/requirements.txt
ENV EXPECT_CUDA=0

FROM base AS gpu
COPY docker/ai/requirements-gpu.txt /tmp/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --requirement /tmp/requirements.txt
ENV EXPECT_CUDA=1
```

- [ ] **Step 6: Validate Python syntax**

Run:

```powershell
py -3.11 -m py_compile docker/ai/check.py ai_pipeline/tests/test_environment.py
```

Expected: no output and exit code 0.

- [ ] **Step 7: Commit only the AI Docker additions**

Run:

```powershell
git add -- docker/ai/Dockerfile docker/ai/requirements-gpu.txt docker/ai/check.py ai_pipeline/tests/test_environment.py
git commit -m "build: add CPU and GPU AI containers"
```

Expected: existing user files in `ai_pipeline/` remain otherwise untouched and unstaged.

## Task 4: Wire Docker Compose and Build Context Safety

**Files:**
- Create: `.dockerignore`
- Create: `compose.yaml`
- Modify: `docs/superpowers/specs/2026-08-20-docker-development-environment-design.md`

- [ ] **Step 1: Create `.dockerignore`**

```text
.git
.github
.dart_tool
.flutter-plugins
.flutter-plugins-dependencies
.idea
.pytest_cache
.superpowers
.venv
.vscode
.worktrees
**/__pycache__
**/*.py[cod]
**/.ipynb_checkpoints
build
coverage
ai_pipeline/data/*
!ai_pipeline/data/download_omnifall.py
ai_pipeline/models/*
!ai_pipeline/models/README.md
ai_pipeline/outputs
ai_pipeline/runs
*.env
.env*
*.pem
*.key
```

- [ ] **Step 2: Create `compose.yaml`**

```yaml
name: fall-detection

x-ai-common: &ai-common
  working_dir: /workspace
  volumes:
    - .:/workspace
    - huggingface-cache:/opt/huggingface-cache
  command:
    - sh
    - -lc
    - python docker/ai/check.py && python -m pytest ai_pipeline/tests -q

services:
  flutter-check:
    build:
      context: .
      dockerfile: docker/flutter/Dockerfile
    volumes:
      - .:/workspace
      - flutter-pub-cache:/opt/flutter-pub-cache
      - flutter-gradle-cache:/opt/gradle-cache

  ai-cpu:
    <<: *ai-common
    build:
      context: .
      dockerfile: docker/ai/Dockerfile
      target: cpu
    environment:
      EXPECT_CUDA: "0"

  ai-gpu:
    <<: *ai-common
    profiles: [gpu]
    build:
      context: .
      dockerfile: docker/ai/Dockerfile
      target: gpu
    environment:
      EXPECT_CUDA: "1"
    gpus: all

volumes:
  flutter-pub-cache:
  flutter-gradle-cache:
  huggingface-cache:
```

- [ ] **Step 3: Correct the approved design's pip-cache wording**

In `docs/superpowers/specs/2026-08-20-docker-development-environment-design.md`, replace the statement that pip uses a named volume with:

```text
- Named volumes luu Pub cache, Gradle cache va Hugging Face cache. Pip download
  cache dung Docker BuildKit cache mount trong qua trinh build image.
```

- [ ] **Step 4: Validate Compose expansion**

Run:

```powershell
docker compose config
docker compose --profile gpu config
```

Expected: both commands print valid expanded YAML and exit 0; the first includes CPU/Flutter services and the second also includes `ai-gpu` with a GPU device request.

- [ ] **Step 5: Commit Compose and safety files**

Run:

```powershell
git add -- .dockerignore compose.yaml docs/superpowers/specs/2026-08-20-docker-development-environment-design.md
git commit -m "build: orchestrate reproducible Docker checks"
```

## Task 5: Add GitHub Docker Checks

**Files:**
- Create: `.github/workflows/docker-checks.yml`

- [ ] **Step 1: Create the workflow**

```yaml
name: Docker checks

on:
  push:
    branches: [main]
  pull_request:

permissions:
  contents: read

jobs:
  flutter:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Build Flutter check image
        run: docker compose build flutter-check
      - name: Analyze, test, and build APK
        run: docker compose run --rm flutter-check

  ai-cpu:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Build AI CPU image
        run: docker compose build ai-cpu
      - name: Run AI CPU smoke tests
        run: docker compose run --rm ai-cpu
```

- [ ] **Step 2: Validate workflow shape locally**

Run:

```powershell
Get-Content -Raw .github/workflows/docker-checks.yml
docker compose config --services
```

Expected: workflow references only services printed by Compose: `flutter-check` and `ai-cpu`.

- [ ] **Step 3: Commit the workflow**

Run:

```powershell
git add -- .github/workflows/docker-checks.yml
git commit -m "ci: run Docker checks for Flutter and AI"
```

## Task 6: Document Team Onboarding

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Append the Docker section without replacing existing user content**

Append this section to `README.md`:

```markdown
## Moi truong Docker cho nhom

Docker giup moi thanh vien chay cung phien ban Flutter, Python va dependency. No
khong thay the Git va khong tu dong giai quyet merge conflict.

### Cai dat tren Windows

```powershell
winget install --exact --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements
```

Khoi dong Docker Desktop voi WSL 2 backend, sau do kiem tra:

```powershell
docker version
docker compose version
docker run --rm hello-world
```

### Lenh dung chung

```powershell
# Flutter: pub get, analyze, test va build debug APK
docker compose run --rm flutter-check

# AI tren CPU
docker compose run --rm ai-cpu

# AI tren NVIDIA GPU
docker compose --profile gpu run --rm ai-gpu
```

Flutter UI van chay tren Android emulator hoac thiet bi that bang `flutter run`.
Docker khong chay emulator Android.

Neu Docker khong ket noi duoc, mo Docker Desktop va chay `docker info`. Neu GPU
profile bao CUDA khong san sang, kiem tra `wsl --status`, cap nhat NVIDIA driver va
xac nhan `nvidia-smi` hoat dong ben trong WSL 2.
```

- [ ] **Step 2: Review only the Docker documentation diff**

Run:

```powershell
git diff -- README.md
```

Expected: the pre-existing README edits remain intact and the Docker section is appended once.

- [ ] **Step 3: Stage only the Docker section**

Because `README.md` already has user changes, create an index-only patch containing only the appended Docker section and apply it with:

```powershell
git diff -- README.md > $env:TEMP\topic4-readme-full.patch
git add -p -- README.md
```

Interactively choose only the hunk containing `## Moi truong Docker cho nhom`; do not stage earlier README changes.

- [ ] **Step 4: Commit the documentation hunk**

Run:

```powershell
git commit -m "docs: add Docker onboarding commands"
```

Expected: the commit contains only the new Docker section. If partial staging cannot isolate it safely, leave `README.md` uncommitted and report that explicitly instead of committing user changes.

## Task 7: Build and Run All Profiles

**Files:** No new files expected.

- [ ] **Step 1: Build default images**

Run:

```powershell
docker compose build flutter-check ai-cpu
```

Expected: both images build successfully with exit code 0.

- [ ] **Step 2: Run Flutter checks**

Run:

```powershell
docker compose run --rm flutter-check
```

Expected: Flutter 3.44.8 is printed; analyze and tests pass; `build/app/outputs/flutter-apk/app-debug.apk` is created.

- [ ] **Step 3: Run AI CPU checks**

Run:

```powershell
docker compose run --rm ai-cpu
```

Expected: imports succeed, output shows `cuda_available=False`, and pytest reports one passing test.

- [ ] **Step 4: Build and run the GPU profile**

Run:

```powershell
docker compose --profile gpu build ai-gpu
docker compose --profile gpu run --rm ai-gpu
```

Expected: output shows PyTorch 2.7.1 CUDA build, `cuda_available=True`, the RTX 3050 device name, and one passing pytest test.

- [ ] **Step 5: Verify generated artifacts remain ignored**

Run:

```powershell
git status --short
git check-ignore -v build ai_pipeline/models ai_pipeline/data
```

Expected: Docker caches/build output are not shown as new Git files. Only known user changes and intentional Docker changes remain.

- [ ] **Step 6: Run final repository checks**

Run:

```powershell
docker compose config --quiet
docker compose --profile gpu config --quiet
git diff --check
git log -7 --oneline
```

Expected: both Compose validations and `git diff --check` exit 0; recent commits show isolated Docker setup commits.

## Task 8: Final Requirement Audit

**Files:** No changes unless verification finds a specific defect.

- [ ] **Step 1: Re-read the approved design and map every acceptance criterion to fresh output**

Run:

```powershell
Get-Content -Raw docs/superpowers/specs/2026-08-20-docker-development-environment-design.md
docker version
docker compose version
docker compose config --quiet
docker compose run --rm flutter-check
docker compose run --rm ai-cpu
docker compose --profile gpu run --rm ai-gpu
git status --short
```

Expected: all ten acceptance criteria in the design have direct evidence. GitHub Actions cannot be claimed green until pushed and run; report it as configured but locally unexecuted unless a remote run is available.

- [ ] **Step 2: Report exact residual risks**

Report these facts if still applicable:

```text
- Docker reduces environment drift; it does not prevent Git merge conflicts.
- Android emulator and iOS builds are outside Docker scope.
- GPU checks require NVIDIA hardware/driver and Docker Desktop GPU passthrough.
- Untracked AI pipeline files must be committed by their owner before CI on a fresh clone can use them.
```

