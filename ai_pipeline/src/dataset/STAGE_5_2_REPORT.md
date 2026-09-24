# Báo cáo Giai đoạn 5.2 — Chuẩn bị CAUCAFall cho YOLO

Ngày thực hiện: **04/09/2026**.

**Trạng thái: hoàn thành việc chuẩn bị dữ liệu và kiểm tra khả năng nạp bằng YOLO.**
Chưa huấn luyện model, chưa đo độ chính xác phát hiện té ngã, chưa commit/push.

## 1. Những việc đã hoàn thành

1. Đọc manifest bước 5.1; kiểm tra đường dẫn, cặp ảnh–nhãn, lớp và split theo người.
2. Tạo bản sao độc lập của 19.999 cặp hợp lệ trong bộ processed. Không dùng hard
   link, không sửa raw, không sao chép video hoặc `classes.txt`.
3. Chuẩn hóa tên đầu ra có người và hoạt động; ảnh và nhãn có cùng tên gốc.
4. Giữ nguyên 4 liên kết sửa lệch tên từ manifest; loại 2 ảnh thiếu nhãn khỏi
   processed nhưng vẫn giữ nguyên chúng trong raw.
5. Sao chép ảnh nguyên nội dung, giữ kích thước 720 × 480. Nhãn chỉ được chuẩn
   hóa UTF-8, BOM, khoảng trắng và xuống dòng; không thay lớp/tọa độ.
6. Tạo cấu hình `caucafall.yaml`, manifest truy vết và các báo cáo kiểm tra.
7. Giải mã toàn bộ ảnh; đối chiếu SHA-256 của nguồn/bản sao; kiểm tra ảnh lặp,
   cặp nhãn, dữ liệu thừa/thiếu và sự độc lập giữa bản sao với raw.
8. Tạo và xem 3 bảng ảnh mẫu có khung nhãn, tổng cộng 18 ảnh.
9. Dùng Ultralytics 8.3.200 nạp toàn bộ ba tập, đối chiếu lớp/số đối tượng với
   manifest và tạo batch thử. Không tải model hoặc chạy training.

## 2. Dữ liệu đầu ra

Thư mục: `D:/Topic4-NCKH/ai_pipeline/data/processed/caucafall_yolo/`.

| Tập | Người | Cặp ảnh–nhãn | nofall | fall |
|---|---|---:|---:|---:|
| Train | Subject 1–7 | 13.244 | 9.101 | 4.143 |
| Validation | Subject 8 | 2.125 | 1.421 | 704 |
| Test | Subject 9–10 | 4.630 | 3.088 | 1.542 |
| **Tổng** | **10 người** | **19.999** | **13.610** | **6.389** |

Đây là split baseline theo người của dự án, không phải tuyên bố về một split
benchmark chính thức. Không chia ngẫu nhiên lại từng frame.

Các tệp chính trong thư mục đầu ra:

- `images/{train,val,test}/` và `labels/{train,val,test}/`.
- `caucafall.yaml`: đường dẫn dataset và hai lớp `0=nofall`, `1=fall`.
- `prepared_manifest.csv`: thông tin từ manifest cũ, đường dẫn mới và mã SHA-256.
- `prepare_report.json`: số lượng, exclusions, cặp sửa tên, hash và kiểm tra ảnh.
- `loader_check_report.json`: kết quả nạp dữ liệu bằng Ultralytics.
- `previews/train_labels.jpg`, `val_labels.jpg`, `test_labels.jpg`: ảnh mẫu QA.
- `labels/train.cache`, `val.cache`, `test.cache`: cache nhãn do Ultralytics tạo;
  không phải bản sao video/ảnh hay model weights.

Hai ảnh không đưa vào processed:

- `Subject.5/Kneel/ars500236.png` — thiếu nhãn.
- `Subject.6/Walk/cams600260.png` — thiếu nhãn.

## 3. Kết quả xác minh

- Giải mã thành công **19.999/19.999 ảnh**, tất cả 720 × 480.
- Không thiếu/thừa cặp ảnh–nhãn so với manifest hợp lệ.
- Mã kiểm tra của ảnh nguồn/bản sao khớp; nhãn nguồn không thay đổi trong lần build.
- Không trùng người giữa train, validation và test.
- Không phát hiện ảnh **trùng nguyên nội dung tệp** giữa các split.
- YOLO nạp đủ **13.244 / 2.125 / 4.630** ảnh; không bỏ qua cặp nào.
- Cả ba tập đều tạo được batch **[2, 3, 640, 640]**: hai ảnh, ba kênh màu,
  kích thước đầu vào 640 × 640. Việc đổi kích thước này diễn ra khi nạp batch,
  không ghi đè ảnh 720 × 480 trên đĩa.
- Bộ kiểm thử AI cuối cùng: **35 passed, 7 subtests passed**, `EXPECT_CUDA=1`.
- `git diff --check` không phát hiện lỗi khoảng trắng.
- Bộ processed và báo cáo sinh tự động được `.gitignore` loại khỏi Git.
- Chỉ còn thư mục hoàn chỉnh `caucafall_yolo`; không còn thư mục build tạm.

Manifest nguồn trước/sau build có cùng SHA-256:

```text
b5bfafa1a9fb25390a21297619d6735d73bc93b060f087b602a4a2e54dfd08e8
```

## 4. Lưu ý chất lượng dữ liệu — không bỏ qua khi báo cáo nghiên cứu

### Ảnh lặp trong cùng split

Phát hiện **46 nhóm ảnh giống nguyên nội dung**, chứa **99 bản lặp ngoài bản đầu**:

| Tập | Nhóm ảnh lặp | Bản lặp ngoài bản đầu |
|---|---:|---:|
| Train | 39 | 56 |
| Validation | 0 | 0 |
| Test | 7 | 43 |

- Không có nhóm lặp nào bị gán mâu thuẫn lớp `fall/nofall`.
- Nội dung tệp nhãn khác nhau trong 46 nhóm này. Kiểm tra tọa độ cho thấy cạnh
  khung có thể lệch tối đa khoảng **38 pixel** trên ảnh 720 × 480, ví dụ nhóm
  bắt đầu bằng `Subject.5/Fall left/cis500044.png`.
- Đây là dấu hiệu lặp frame và không nhất quán annotation trong nguồn dữ liệu,
  không phải lỗi ghép file do bước 5.2. Không tự ý xóa, sửa nhãn hoặc đổi test set.
- Bộ hiện tại giữ đúng protocol/manifest bước 5.1. Nếu thử loại ảnh lặp hoặc sửa
  nhãn, cần tạo một phiên bản dữ liệu mới có ghi chép và so sánh riêng.

### Kiểm tra ảnh mẫu và phạm vi kết luận

Đã xem 18 ảnh mẫu: khung nhìn chung bao quanh người và lớp hiển thị phù hợp với
trạng thái đứng/di chuyển so với nằm/ngã trong các mẫu đã xem. Đây không phải
kiểm định thủ công toàn bộ 19.999 nhãn, cũng chưa đủ xác định một sự kiện ngã
chỉ từ một ảnh.

Các ảnh mẫu validation của Subject 8 là ảnh xám/thiếu sáng, trong khi ảnh mẫu
train/test chủ yếu có màu. Cần lưu ý khác biệt điều kiện ghi hình khi phân tích
kết quả; chưa thống kê toàn bộ chế độ ánh sáng của dataset.

Phép kiểm tra SHA-256 chỉ phát hiện ảnh trùng nguyên tệp, không phát hiện mọi
ảnh gần giống nhau. Split theo người trong cùng bối cảnh không chứng minh model
sẽ tổng quát tốt sang camera EZVIZ hoặc không gian quán cà phê.

## 5. Mã nguồn và hướng dẫn đã bổ sung

- `ai_pipeline/src/dataset/caucafall_prepare.py`: chuẩn bị và xác minh dataset.
- `ai_pipeline/src/dataset/caucafall_loader_check.py`: kiểm tra bằng YOLO thật.
- `ai_pipeline/tests/test_caucafall_prepare.py`: kiểm thử chức năng và tình huống lỗi.
- `ai_pipeline/src/dataset/README.md`: hướng dẫn, ràng buộc và các lệnh kiểm tra.
- `README.md`: bổ sung phần Giai đoạn 5.2, giữ các nội dung đã có.

Công cụ không ghi đè bộ processed có sẵn. Khi chạy lỗi, thư mục staging được
giữ lại để kiểm tra; chỉ lần build đạt đầy đủ mới được công bố thành thư mục đích.

## 6. Dung lượng và trạng thái Git

Tại thời điểm đo sau khi kiểm tra bằng YOLO:

- Đầu ra: **40.008 tệp**, **8.198.291.379 byte**, khoảng **7,635 GiB**.
- Ổ D còn khoảng **60,845 GiB trống**.
- Nhánh đang dùng: `codex/docker-development-environment`.
- Chưa commit hoặc push trong bước này; các thay đổi có sẵn của người dùng được giữ lại.

## 7. Bước tiếp theo

Giai đoạn 5.3: cấu hình một lần huấn luyện thử nhỏ để kiểm tra model, GPU, batch
và bộ nhớ; sau đó mới chạy baseline dài hơn. Khi làm báo cáo kết quả cần ghi rõ
split, ảnh lặp, khác biệt điều kiện ghi hình và đánh giá trên camera thực tế.

**Không cần chạy lại lệnh tạo dữ liệu.** Khi muốn xác minh lại bộ hiện có, chạy
từ `D:/Topic4-NCKH`:

```powershell
.\.venv\Scripts\python.exe -m ai_pipeline.src.dataset.caucafall_prepare --verify-only
```

Tham chiếu cấu trúc ảnh/nhãn và YAML:
[Ultralytics — Object Detection Datasets](https://docs.ultralytics.com/datasets/detect/).
