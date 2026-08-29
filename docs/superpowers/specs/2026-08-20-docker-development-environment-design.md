# Docker Development Environment Design

## Muc tieu

Tao moi truong Docker nhat quan cho hai nhanh cua repository Fall Detection:

- Kiem tra va build ung dung Flutter bang dung Flutter 3.44.8 / Dart 3.12.2.
- Chay AI pipeline tren Python 3.11 voi hai lua chon PyTorch CPU va NVIDIA GPU.
- Tao cung mot bo lenh cho thanh vien trong nhom va cho GitHub Actions, qua do giam
  loi do khac phien ban SDK, dependency hoac cau hinh may.

Docker khong thay the Git va khong ngan xung dot merge. Thiet ke nay chi dam bao
code duoc kiem tra trong moi truong co phien ban co dinh truoc khi merge.

## Pham vi

### Bao gom

- Cai Docker Desktop tren may Windows hien tai bang `winget`.
- Su dung Docker Desktop voi WSL 2 backend.
- Cau hinh Docker Compose cho Flutter, AI CPU va AI GPU.
- Pin phien ban image va dependency, khong dung tag `latest`.
- Them smoke check, tai lieu onboarding va GitHub Actions cho push/pull request.
- Xac minh NVIDIA GPU passthrough tren may co GPU tuong thich.

### Khong bao gom

- Chay Android emulator ben trong container.
- Chay iOS build, vi iOS build can macOS/Xcode.
- Tai dataset OmniFall hoac model weights vao Docker image.
- Commit token Hugging Face, dataset, model weights, cache hoac output thi nghiem.
- Thay doi logic Flutter hay thuat toan AI pipeline.

## Kien truc

`compose.yaml` la entrypoint chung, gom ba service doc lap:

1. `flutter-check`
   - Dung image Flutter pin tai phien ban 3.44.8.
   - Mount source repository vao container.
   - Chay lan luot `flutter pub get`, `flutter analyze`, `flutter test` va
     `flutter build apk --debug`.
   - Dung named volumes cho Pub cache va Gradle cache.

2. `ai-cpu`
   - Dung Python 3.11 64-bit.
   - Cai dependency tu requirements CPU da pin.
   - Mount source, data, models va outputs thay vi copy du lieu lon vao image.
   - Chay import smoke test va `pytest` mac dinh.

3. `ai-gpu`
   - Chi duoc kich hoat qua Compose profile `gpu`.
   - Dung PyTorch 2.7.1 / torchvision 0.22.1 voi CUDA 12.6.
   - Khai bao `gpus: all` de Docker Desktop cap GPU NVIDIA cho container.
   - Chay smoke test bat buoc xac nhan `torch.cuda.is_available()` la `True`.

Flutter UI van chay tren Android emulator hoac thiet bi that tu Windows. Container
Flutter chi la moi truong kiem tra va build co the lap lai.

## Cau truc file

- `compose.yaml`: dinh nghia ba service, profile GPU, mounts va named volumes.
- `.dockerignore`: loai bo Git metadata, build output, cache, dataset, model va
  secrets khoi build context.
- `docker/flutter/Dockerfile`: image kiem tra/build Flutter duoc pin phien ban.
- `docker/flutter/check.sh`: chuoi lenh Flutter dung chung giua local va CI.
- `docker/ai/Dockerfile`: image Python 3.11 dung chung, chon CPU/GPU bang build
  target hoac build argument co gia tri ro rang.
- `docker/ai/requirements-gpu.txt`: dependency GPU pin rieng, khong ghi de
  requirements CPU hien tai.
- `docker/ai/check.py`: smoke check dependency va CUDA theo bien moi truong.
- `.github/workflows/docker-checks.yml`: build va chay Flutter check cung AI CPU
  tren push/pull request.
- `README.md`: huong dan cai dat, onboarding, cac lenh Compose va xu ly loi.

## Luong su dung

### Onboarding

1. Cai Docker Desktop bang `winget install --exact --id Docker.DockerDesktop`.
2. Khoi dong Docker Desktop va su dung WSL 2 backend.
3. Xac minh Docker Engine bang `docker info` va `docker run --rm hello-world`.
4. Build cac image mac dinh bang `docker compose build`.
5. Chay `docker compose run --rm flutter-check` va
   `docker compose run --rm ai-cpu`.
6. Tren may NVIDIA, chay
   `docker compose --profile gpu run --rm ai-gpu`.

### Lam viec hang ngay

- Truoc khi push thay doi Flutter, chay service `flutter-check`.
- Truoc khi push thay doi AI, chay `ai-cpu`; neu code phu thuoc GPU thi chay them
  `ai-gpu` tren may NVIDIA.
- GitHub Actions lap lai Flutter check va AI CPU tren moi push/pull request.
- GPU khong chay tren GitHub-hosted runner thong thuong; local GPU smoke check la
  cong kiem tra bat buoc cho thay doi GPU-specific.

## Quan ly dependency va cache

- Flutter, Dart, Python, PyTorch, torchvision va CUDA duoc pin phien ban.
- Named volumes luu Pub cache, Gradle cache va Hugging Face cache. Pip download
  cache dung Docker BuildKit cache mount trong qua trinh build image.
- Source code duoc bind mount de thay doi local co hieu luc ngay trong container.
- Dataset, model weights, notebook checkpoints, build output va experiment output
  tiep tuc bi `.gitignore` va `.dockerignore` loai bo.
- Token nhu `HF_TOKEN` chi duoc truyen luc runtime qua environment, khong dung
  Docker build argument va khong ghi vao Compose.

## Xu ly loi

- Neu Docker Engine chua chay, README huong dan mo Docker Desktop va kiem tra
  `docker info`.
- Neu WSL 2 hoac virtualization khong san sang, dung `wsl --status` va huong dan
  bat Virtual Machine Platform/virtualization truoc khi build.
- Neu GPU profile khong nhin thay CUDA, `check.py` tra exit code khac 0 va in ro
  ket qua `torch.cuda.is_available()` cung thong tin driver/container.
- Neu dependency khong cai duoc, Docker build dung ngay; khong tu dong bo pin hay
  chuyen sang `latest`.
- Neu Flutter analyze, test hoac build that bai, `check.sh` dung tai lenh dau tien
  bi loi va tra exit code cho local shell/GitHub Actions.

## Kiem thu va tieu chi chap nhan

Trien khai duoc chap nhan khi co bang chung moi cho tat ca cac muc sau:

1. `docker version` va `docker compose version` hoat dong sau khi cai dat.
2. `docker run --rm hello-world` ket noi duoc Docker Engine.
3. `docker compose config` hop le.
4. `docker compose build flutter-check ai-cpu` thanh cong.
5. `docker compose run --rm flutter-check` chay analyze, test va build APK thanh
   cong.
6. `docker compose run --rm ai-cpu` import duoc dependency va chay `pytest`.
7. `docker compose --profile gpu build ai-gpu` thanh cong.
8. `docker compose --profile gpu run --rm ai-gpu` xac nhan CUDA san sang tren RTX
   3050 cua may hien tai.
9. Git status khong hien cache, dataset, model weights, secrets hoac build output
   do Docker tao ra.
10. GitHub Actions dung cung scripts voi local Compose cho Flutter va AI CPU.

## Quyet dinh va danh doi

- Chon ba service thay vi mot image tong hop de moi nhanh co dependency va cache
  doc lap, image nho hon va de nang cap hon.
- Chon CPU lam duong mac dinh de moi thanh vien va CI deu chay duoc.
- Chon GPU la profile tuy chon vi no phu thuoc phan cung, driver va Docker Desktop.
- Khong container hoa emulator vi do phuc tap, cham va it on dinh tren Windows;
  Flutter container tap trung vao kiem tra/build co the lap lai.
- Them GitHub Actions de phat hien loi truoc khi merge, nhung khong tu dong push,
  merge hoac sua xung dot Git.
