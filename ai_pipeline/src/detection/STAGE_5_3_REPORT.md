# Báo cáo bước 5.3 — Huấn luyện thử YOLO11n trên CAUCAFall

Ngày thực hiện: **04/09/2026**. Dự án: `D:\Topic4-NCKH`.

## 1. Kết luận

**Hoàn thành kiểm tra kỹ thuật bước 5.3:** chọn subset → nạp ảnh/nhãn → huấn
luyện trên RTX 3050 → lưu checkpoint → nạp lại → dự đoán ảnh validation.

Đây là smoke test, **không phải model đã huấn luyện đầy đủ hoặc đủ chất lượng
để cảnh báo té ngã**. Không dùng tập test và không kết nối model với RTSP.

Lần thành công: `ai_pipeline/runs/step5_3_20260904_smoke_retry/`.
Lần lỗi được giữ nguyên: `ai_pipeline/runs/step5_3_20260904_smoke/`.
Không commit/push GitHub trong bước này. Branch vẫn là
`codex/docker-development-environment`; HEAD tại thời điểm chạy:
`e3405bdda9fe22fbaf646114d2959113aaca7a25`. Working tree đã có thay đổi từ trước;
không ghi đè hay gom các thay đổi đó vào commit.

## 2. Vì sao cần làm bước này?

Bước 5.2 xác nhận dữ liệu đúng định dạng và loader đọc được. Nó chưa kiểm tra
backpropagation, cập nhật trọng số, lưu checkpoint và dùng model đã lưu.
Bước 5.3 kiểm tra những khâu đó với tập nhỏ trước khi tốn thời gian học trên
hơn 13 nghìn ảnh train. Thực tế lần này phát hiện một lỗi môi trường Polars
chỉ xuất hiện khi YOLO lưu model; đây là lỗi mà kiểm tra ảnh/nhãn trước đó
không phát hiện được.

## 3. Model và cấu hình đã sử dụng

| Thành phần | Giá trị thực tế |
|---|---|
| Kiến trúc | YOLO11n **detection** |
| Khởi tạo | `yolo11n.pt` pretrained COCO, tải release chính thức |
| Đầu ra của model học lại | 2 lớp: `0=nofall`, `1=fall`, kèm bounding box |
| Tham số model 2 lớp trước fuse | 2.590.230 |
| Chuyển từ pretrained | 448/499 mục trọng số, theo log Ultralytics |
| Thư viện | Ultralytics 8.3.200 — không có nghĩa dùng YOLOv8 |
| Python / Torch | Python 3.11.9 / Torch 2.7.1+cu126 |
| CUDA của Torch / driver | 12.6 / NVIDIA driver 591.86 |
| GPU | NVIDIA GeForce RTX 3050 Laptop GPU, 4 GB |
| Epoch | 3, tức đi qua tập train nhỏ 3 lần |
| Kích thước đầu vào | 640; thư viện resize/letterbox khi nạp |
| Batch train / val | 2 / 4 (val gấp đôi batch train theo thư viện) |
| Workers / seed | 0 / 42 |
| Optimizer | AdamW, lr ban đầu 0.001, nbs=2 |
| Learning rate theo epoch | 0.001 → 0.00067 → 0.00034 |
| AMP | Có; kiểm tra tương thích AMP đạt |
| Augmentation | Tắt biến đổi màu/hình học, mosaic, mixup, cutmix trong lần thử |
| Warmup / image cache | 0 epoch / không cache toàn bộ ảnh vào RAM |

Đây là **transfer learning**: bắt đầu từ model đã học đặc trưng hình ảnh, đổi
đầu ra và học tiếp bằng nhãn CAUCAFall. Model COCO gốc chưa biết hai lớp
`fall`/`nofall` của dự án. Không huấn luyện YOLO từ số không.

Không đổi Torch, Ultralytics hoặc Polars đã cài trong môi trường. Có ghi lại
danh sách phiên bản package thực tế, không cài lại toàn bộ dependency.

## 4. Dữ liệu thực sự đưa vào YOLO

Bộ processed đầy đủ của bước 5.2 vẫn giữ 19.999 cặp ảnh/nhãn. Lần này chỉ dùng:

| Tập | Người | nofall | fall | Tổng |
|---|---|---:|---:|---:|
| Train thử | Subject 1–7 | 140 | 140 | 280 |
| Validation thử | Subject 8 | 40 | 40 | 80 |
| Test | Không dùng | 0 | 0 | 0 |

Mỗi người train có 20 ảnh/lớp. Ảnh được xếp hạng cố định bằng SHA256(seed và
đường dẫn), lấy luân phiên theo hoạt động trong từng nhóm người/lớp. Không
lấy vài trăm frame đầu cùng một video. Subset bao phủ 10 tên hoạt động có trong
manifest; ảnh nhãn `nofall` có thể nằm trong video tên `Fall ...`.

Không gán nhãn lại. Nhãn bbox và lớp được kế thừa từ dữ liệu đã kiểm tra.
Không suy nhãn từ tên thư mục hoạt động. Không trộn người ở train với val.

Các kiểm tra khi tạo subset:

- Loại ảnh lặp hash trong subset; không sửa cách xử lý ảnh trùng ở bộ đầy đủ.
- Đối chiếu SHA256 của ảnh/nhãn nguồn với manifest bước 5.2.
- Sao chép độc lập, đối chiếu hash bản sao và kiểm tra ảnh giải mã được 720×480.
- Kiểm tra nhãn YOLO hợp lệ, đúng một bbox và class đúng manifest.
- YAML riêng chỉ có train/val, không có test.
- Cache nhãn YOLO được tạo trong bản sao subset, không trong bộ processed.
- Đọc metadata manifest để chọn ảnh nhưng không mở ảnh/nhãn thuộc test.

SHA256 manifest processed trước/sau lần chạy vẫn là:
`69fddf9c4a3416d0faa8387fb3e6faef114754e645e46b89462ee1ff73b88eaa`.

SHA256 manifest subset giống nhau giữa hai lần chạy:
`644c7d2e6ee93d72049675a5e427847928715b51b630c620e7110c4c9243ed98`.

## 5. Lỗi đã gặp và cách xử lý

Lần đầu học xong epoch 1, validation chạy được, nhưng lỗi khi YOLO chuẩn bị lưu
checkpoint: `RuntimeError: unknown feature flag: 'sse3'` từ Polars 1.44.1.

Chẩn đoán độc lập cho thấy:

- `platform.machine()` trả về chuỗi rỗng.
- Tiến trình thiếu `PROCESSOR_ARCHITECTURE` và `PROCESSOR_ARCHITEW6432`.
- Windows/.NET xác nhận OSArchitecture là X64; Python là `win-amd64`.
- Đặt `PROCESSOR_ARCHITECTURE=AMD64` trong riêng phiên chạy đã giúp Polars import
  và chuyển bảng thành dictionary bình thường.

Đã chạy lại đúng cấu hình/dữ liệu, chỉ sửa thông tin môi trường tiến trình.
Không thay package, không vá source thư viện, không đặt `POLARS_SKIP_CPU_CHECK`
và không thay đổi cấu hình Windows toàn hệ thống. Không có bằng chứng đây là
lỗi thiếu SSE3 vật lý hay lỗi hết VRAM trên laptop.

Mã hiện kiểm tra kiến trúc Windows và Polars ngay từ đầu, trước khi sao chép
subset/huấn luyện. Cách kiểm tra và khắc phục có điều kiện được ghi trong README.

## 6. Kết quả huấn luyện thực tế

Lần thành công bắt đầu khoảng **11:12:57**, kết thúc **11:14:08**, giờ Việt Nam.
Thời gian toàn chương trình: **70,91 giây**; thời gian trong lời gọi huấn luyện
(gồm chuẩn bị trainer, validation và lưu kết quả): **60,36 giây**.
Vòng 3 epoch trong CSV có thời gian cộng dồn **49,29 giây**. Các mốc này không
tính thời gian viết code, chẩn đoán, unit test hay lần chạy thất bại trước đó.

Các số bên dưới lấy từ `train/results.csv`, không phải đo trên tập test:

| Epoch | Train box loss | Train class loss | Val box loss | Val class loss | mAP@50 | mAP@50–95 |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 2,34750 | 3,64837 | 2,99305 | 8,97669 | 0,02375 | 0,00396 |
| 2 | 2,13205 | 1,70794 | 2,65376 | 2,67412 | 0,25974 | 0,07086 |
| 3 | 1,84202 | 1,32560 | 2,36966 | 1,94923 | 0,62988 | 0,23408 |

Epoch 3: precision 0,56738, recall 0,70000 theo đánh giá của thư viện. Loss/metric
đều hữu hạn, không NaN/Inf. Loss giảm trong 3 lượt, nhưng chưa thể kết luận hội tụ.
Lượt đánh giá cuối sau nạp/fuse `best.pt` in mAP@50 khoảng 0,631 và mAP@50–95
khoảng 0,235; khác nhẹ với hàng CSV epoch 3. Báo cáo không trộn hai nguồn số đo.

**mAP@50 khoảng 63% không có nghĩa model phát hiện đúng 63% mọi ca ngã.** Đây là
điểm đánh giá detection trên 80 ảnh validation của một người, tại tiêu chí chồng
khung tương ứng, không phải accuracy của hệ thống cảnh báo. mAP@50–95 đánh giá
khắt khe hơn về độ khớp bbox. Cần đánh giá đầy đủ và theo sự kiện sau này.

Bộ cấp phát PyTorch ghi nhận đỉnh allocated 419.777.024 byte (~400,33 MiB),
reserved 434.110.464 byte (414 MiB). Đây **không phải tổng VRAM** gồm Windows,
CUDA context, ứng dụng khác và driver. Cấu hình batch 2 chạy thành công trên
máy này; không suy ra mọi cấu hình/model đều vừa 4 GB.

## 7. Checkpoint và dự đoán sau khi nạp lại

Đã có hai file, mỗi file 5.447.322 byte (~5,20 MiB):

- `train/weights/best.pt`: tốt nhất theo validation của lần smoke.
- `train/weights/last.pt`: trạng thái checkpoint cuối.

SHA256 best:
`1d4c185dea22a71e6a304c830631ea6c2f71460eded011e05221e99ef4d31546`.
SHA256 last:
`4582a4e304dee02a948fec3450ba7abf05a7ba5a413fc9bd7a01155f7518f59f`.

Đã kiểm tra `best.pt` nạp lại có đúng class names. Một tensor backbone
`model.0.conv.weight` thay đổi tối đa 0,0330200 so với khởi tạo, vượt sai số
serialization, xác nhận có cập nhật trọng số thực tế.

Đã dự đoán 6 ảnh validation cố định, **confidence=0.25**, gồm 3 ảnh/lớp:

| Ảnh Subject 8 | Nhãn thật | Đầu ra ở ngưỡng 0,25 |
|---|---|---|
| Fall backwards / cas800050 | nofall | Không có bbox |
| Fall forward / cfs800039 | nofall | Không có bbox |
| Fall left / cis800031 | nofall | Không có bbox |
| Fall backwards / cas800171 | fall | 1 bbox fall, confidence 0,5094 |
| Fall forward / cfs800096 | fall | Không có bbox |
| Fall left / cis800109 | fall | 1 bbox fall, confidence 0,5450 |

Đã mở kiểm tra các ảnh minh họa lớp fall và biểu đồ kết quả: 2 ảnh có khung dự
đoán, 1 ảnh fall bị bỏ sót tại ngưỡng đã cố định. **Không có bbox không đồng
nghĩa hệ thống đã xác nhận nofall** — trong 4 ảnh không có bbox có 1 ảnh thật sự
mang nhãn fall. Không hạ ngưỡng hay đổi mẫu sau khi xem kết quả để làm đẹp báo cáo.

Ngoài kiểm tra trong runner, đã dùng **một tiến trình Python mới** nạp cả
`best.pt` và `last.pt`, xác nhận cả hai đều có 2 lớp đúng. Dùng best dự đoán một
ảnh validation (cas800171) trên **CPU cùng laptop**: có bbox fall, confidence
0,50937, so với GPU khoảng 0,50939. Chưa thử train CPU hoặc chạy máy khác.

Các thời gian inference ở đây là phép thử ảnh đơn/batch trong môi trường hiện
tại, có ảnh chịu warmup; **không công bố FPS realtime camera từ các số đó**.

## 8. Mã và tài liệu đã thêm/sửa

File mới:

- `ai_pipeline/configs/caucafall_smoke.yaml`: cấu hình nhỏ, dễ kiểm tra/chỉnh.
- `ai_pipeline/src/detection/__init__.py`: khởi tạo module.
- `ai_pipeline/src/detection/smoke_data.py`: chọn, kiểm tra và sao chép subset.
- `ai_pipeline/src/detection/smoke_train.py`: môi trường, trọng số, train, reload,
  predict và báo cáo. Giới hạn tối đa 5 epoch, batch 4, train 560 ảnh/val 160 ảnh
  để công cụ smoke không vô tình biến thành lần chạy lớn.
- `ai_pipeline/tests/test_smoke_training.py`: 17 bài kiểm tra mới.
- `ai_pipeline/src/detection/README.md`: lệnh chạy, đầu ra, lỗi và tính di chuyển.
- Báo cáo này.

Cập nhật bổ sung (giữ các nội dung trước): `README.md` gốc và
`ai_pipeline/models/README.md`. Không sửa module camera hoặc dataset bước 5.2.

Kết quả tự động:

- **52 tests passed, 18 subtests passed**, toàn bộ `ai_pipeline/tests`.
- Có kiểm tra chọn mẫu lặp lại được, tách người, bỏ test, đủ lớp, tránh trùng,
  giới hạn cấu hình, chống đường dẫn thoát thư mục, hash sai, nhãn sai, dry-run
  không ghi file, trọng số không tin cậy, loss/metric lỗi và preflight Polars.
- `git diff --check` không có lỗi whitespace; Git chỉ nhắc chuẩn hóa LF/CRLF.
- Git xác nhận pretrained và checkpoint/runs đang bị ignore, không đưa vào Git.

## 9. Dung lượng và khả năng chạy lại

- Subset ảnh/nhãn mỗi lần: 142.869.208 byte, khoảng 136,25 MiB.
- Toàn bộ lần thành công: khoảng 152,57 MiB khi kiểm tra.
- Lần lỗi giữ để chẩn đoán: khoảng 138,67 MiB.
- Pretrained tải mới: 5.613.764 byte, khoảng 5,35 MiB.
- Tổng hai lần + pretrained khoảng **297 MiB**, không tải lại CAUCAFall.
- Ổ D còn khoảng **60,56 GiB** lúc kiểm tra. Không xóa file/dataset của bạn.

Mỗi lần lưu config, `args.yaml` thực tế, manifest subset, hash, package versions,
GPU/driver, log và source snapshot. Cấu hình mặc định không chứa đường dẫn ổ D;
YAML chạy được tạo theo vị trí dataset của máy đó. Thư mục output đã tồn tại
sẽ bị từ chối, không ghi đè.

Người khác vẫn cần môi trường Python/dependency phù hợp và dataset đã chuẩn bị;
clone Git không tự mang theo dữ liệu và trọng số. GPU NVIDIA khác có thể dùng
cùng model khi đáp ứng driver/CUDA/VRAM, nhưng phải chạy smoke test riêng để
xác minh. Chưa xác nhận Docker, AMD/MPS, hệ điều hành hoặc máy khác trong bước
này. Seed và snapshot không bảo đảm kết quả giống từng bit giữa phần cứng khác nhau.

## 10. Hiện tại đang ở đâu và bước tiếp theo?

- 5.1: kiểm kê/manifest dữ liệu — đã làm.
- 5.2: chuẩn bị và kiểm tra dữ liệu YOLO — đã làm.
- **5.3: huấn luyện thử nhỏ, lưu/nạp/predict — đã hoàn thành về kỹ thuật.**
- Tiếp theo 5.4: chốt cấu hình và huấn luyện baseline trên toàn tập train
  **13.244 ảnh**, theo dõi validation **2.125 ảnh**; không dùng test **4.630 ảnh**
  để chọn epoch/tham số/ngưỡng.

Sau huấn luyện đầy đủ mới tiếp tục đánh giá phù hợp, đưa inference vào luồng
camera, xử lý theo thời gian/giảm cảnh báo sai và kết nối backend/app. Bước này
không tự triển khai các phần đó, không sửa Notion và không push GitHub.

## 11. Nguồn và bằng chứng

Bằng chứng chính nằm trong thư mục lần thành công: `smoke_report.json`,
`train/results.csv`, `train/args.yaml`, `console.log`, `environment.json`,
`package_versions.json`, `dataset/subset_manifest.csv`,
`reload_predictions/predictions.json`, biểu đồ và hai checkpoint.

Tài liệu tham chiếu:

- [YOLO11 — Ultralytics](https://docs.ultralytics.com/models/yolo11/).
- [Huấn luyện YOLO — Ultralytics](https://docs.ultralytics.com/modes/train/).
- [Release trọng số đã dùng](https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt).

Các chi tiết tương thích được đối chiếu với chính source Ultralytics 8.3.200
và Polars 1.44.1 đang cài, không chỉ dựa trên tài liệu phiên bản mới nhất.
