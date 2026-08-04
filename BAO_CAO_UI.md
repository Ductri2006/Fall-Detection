# BÁO CÁO HOÀN THÀNH TÍCH HỢP UI & KIỂM THỬ ỨNG DỤNG GIÁM SÁT TÉ NGÃ (FALL DETECTION FLUTTER APP)

---

## 1. Tóm tắt công việc đã hoàn thành & Công việc chưa thực hiện

### A. Công việc hoàn thành (100% UI / State / Validation / Verification)
- **Hệ thống Design System & Typography**: Đã xây dựng hoàn chỉnh giao diện Warm Guardian theo đúng bản thiết kế phê duyệt. Bảng màu tuân thủ nghiêm ngặt tiêu chuẩn tương phản WCAG AA (Red Surface, Amber Surface, Green Surface, Slate Navy Text).
- **Trang chủ (`HomeScreen`)**:
  - Banner cảnh báo khẩn cấp `ActiveAlertBanner` linh hoạt theo trạng thái (`pending` / `needsHelp`).
  - Danh sách camera grid/list đáp ứng theo breakpoint màn hình (`< 400dp` tự động chuyển 1 cột, `>= 400dp` 2 cột).
  - Khối tóm tắt theo dõi khu vực nguy hiểm (Cầu thang).
- **Luồng Live View & Thao tác quyết định (`LiveViewScreen` & `DecisionCards`)**:
  - Hiển thị 16:9 Viewport kèm nhãn cảnh báo khu vực nguy hiểm.
  - Bộ thẻ quyết định trực tiếp: **Người thân an toàn** (có thanh Hoàn tác 3.5 giây), **Cần trợ giúp** (bật bottom sheet chọn liên hệ người thân hoặc 115).
  - Tích hợp điều hướng gọi điện qua `UrlLauncherAdapter`.
- **Lịch sử sự kiện & Chi tiết (`EventHistoryScreen` & `EventDetailScreen`)**:
  - Bộ lọc trạng thái đa năng (Tất cả, Cần hỗ trợ, An toàn, Báo giả).
  - Timeline nhật ký thao tác (Audit Trail) hiển thị theo đúng thứ tự thời gian, ánh xạ ID tài khoản thành tên hiển thị thực tế (ví dụ: `user_minh_anh` -> `Nguyễn Minh Anh`).
- **Liên kết hộ gia đình & Cài đặt (`LinkHouseholdScreen` & `SettingsScreen`)**:
  - Giao diện đăng nhập / liên kết hộ gia đình với ô nhập số điện thoại chuẩn Việt Nam (10 chữ số, bắt đầu bằng 0), nút bấm có trạng thái loading, nút quét QR hỗ trợ trợ năng (Accessibility semantics).
  - Màn hình cài đặt cho phép quản lý thành viên, bật/tắt thông báo theo 5 khu vực, hiển thị hướng dẫn tích hợp Telegram Bot, và nút Đăng xuất / Hủy liên kết kèm thoại xác nhận.
- **Điều hướng & Quản lý phiên (`GoRouter` & `AppShell`)**:
  - Đã thay thế toàn bộ temporary route stubs bằng màn hình thực tế.
  - Tự động điều hướng / redirect khi tài khoản ở trạng thái liên kết hay hủy liên kết.
  - Ẩn thanh bottom `NavigationBar` ở các màn hình phụ như Live View và Chi tiết sự kiện.
- **Kiểm thử tự động (Goldens, Unit, Widget, Integration)**:
  - 100% tests vượt qua (**103/103 unit & widget tests pass**, **2/2 end-to-end integration tests pass**, Tổng **105/105 tests pass**).
  - Bổ sung bộ ảnh kiểm thử thị giác Golden Baselines (`home_pending_320x568.png`, `home_needs_help_390x844.png`, `home_tablet_800x1280.png`).
  - Đã thực hiện kiểm tra độ tương thích giao diện tại 3 tỉ lệ font (`textScale = 1.0`, `1.3`, `2.0`).

### B. Công việc chưa thực hiện (Theo scope UI Mock Frontend)
- Chưa nối API thực tế với Backend FastAPI / Dio (đang dùng Repositories Mock bất đồng bộ).
- Chưa tích hợp luồng phát video MJPEG / RTSP thực sự (đang dùng `SnapshotFallback` asset).
- Chưa nhận Push Notification thực tế qua Firebase Cloud Messaging (FCM).

---

## 2. Danh sách tệp tin Tạo mới & Chỉnh sửa (Created & Modified Files)

### A. Tệp tin tạo mới (Created Files)
- `lib/core/theme/app_colors.dart`
- `lib/core/theme/app_spacing.dart`
- `lib/core/theme/app_theme.dart`
- `lib/core/platform/dialer_adapter.dart`
- `lib/core/widgets/status_badge.dart`
- `lib/core/widgets/active_alert_banner.dart`
- `lib/core/widgets/camera_card.dart`
- `lib/core/widgets/app_async_view.dart`
- `lib/core/widgets/empty_state.dart`
- `lib/core/widgets/snapshot_fallback.dart`
- `lib/features/home/presentation/home_screen.dart`
- `lib/features/cameras/presentation/camera_list_screen.dart`
- `lib/features/cameras/presentation/live_view_screen.dart`
- `lib/features/events/presentation/event_history_screen.dart`
- `lib/features/events/presentation/event_detail_screen.dart`
- `lib/features/events/presentation/widgets/decision_cards.dart`
- `lib/features/events/presentation/widgets/emergency_bottom_sheet.dart`
- `lib/features/events/presentation/widgets/event_list_item.dart`
- `lib/features/household/presentation/link_household_screen.dart`
- `lib/features/settings/presentation/settings_screen.dart`
- `integration_test/alert_flow_test.dart`
- `test/goldens/warm_guardian_golden_test.dart`
- `test/goldens/home_pending_320x568.png`
- `test/goldens/home_needs_help_390x844.png`
- `test/goldens/home_tablet_800x1280.png`
- `BAO_CAO_UI.md`

### B. Tệp tin chỉnh sửa (Modified Files)
- `pubspec.yaml`
- `pubspec.lock`
- `lib/main.dart`
- `lib/app/app.dart`
- `lib/app/router/app_router.dart`
- `lib/app/bootstrap/app_providers.dart`
- `lib/features/cameras/domain/camera.dart`
- `lib/features/cameras/data/mock_camera_repository.dart`
- `lib/features/events/domain/fall_event.dart`
- `lib/features/events/domain/fall_event_action.dart`
- `lib/features/events/data/mock_event_repository.dart`
- `lib/features/household/domain/household_member.dart`
- `lib/features/household/data/mock_household_repository.dart`

---

## 3. Các thư viện phụ thuộc đã thêm (Packages Added)

- `flutter_riverpod` (^3.4.2): Quản lý state tập trung và DI cho Repositories.
- `go_router` (^17.3.0): Điều hướng ứng dụng theo đường dẫn URL, hỗ trợ `StatefulShellRoute`.
- `intl` (^0.20.3): Định dạng ngày giờ và số liệu theo chuẩn Tiếng Việt (`vi_VN`).
- `url_launcher` (^6.3.2): Mở ứng dụng điện thoại mặc định khi gọi cấp cứu 115 hoặc người thân.
- `integration_test` (SDK Flutter): Khung kiểm thử tích hợp End-to-End.
- `url_launcher_platform_interface` (^2.3.2): Mocking interface cho kiểm thử luồng gọi điện.

---

## 4. Các lệnh hướng dẫn chạy dự án (Commands)

### Cài đặt phụ thuộc:
```powershell
flutter pub get
```

### Kiểm tra định dạng code & phân tích tĩnh:
```powershell
dart format --output=none --set-exit-if-changed lib test integration_test
flutter analyze
```

### Chạy toàn bộ Unit & Widget Tests:
```powershell
flutter test
```

### Cập nhật và kiểm tra Golden Baselines:
```powershell
flutter test --update-goldens test/goldens/warm_guardian_golden_test.dart
flutter test test/goldens/warm_guardian_golden_test.dart
```

### Chạy kiểm thử tích hợp (Integration Tests):
```powershell
flutter test integration_test/alert_flow_test.dart -d flutter-tester
```

### Khởi chạy ứng dụng thực tế (Dev App):
```powershell
flutter run
```

---

## 5. Giả định từ Bản thiết kế được duyệt (Assumptions from Approved Spec)

1. **Default Linked State**: Ứng dụng mặc định mở ở trạng thái hộ gia đình đã liên kết (`linked = true`) để phục vụ kiểm thử nhanh và demo trải nghiệm người dùng ngay tại Trang chủ.
2. **Deterministic Mock Data**: Dữ liệu sự kiện té ngã và danh sách camera được giả lập bất đồng bộ với các độ tin cậy và mốc thời gian cố định.
3. **No Real Hardware Integration**: Các thao tác gọi điện (115 / người thân) mở dialer ứng dụng điện thoại thực tế qua `url_launcher`, không giả định thực hiện cuộc gọi qua mạng di động tự động background.

---

## 6. Định hướng phát triển tiếp theo (Next Technical Milestones)

1. **Tích hợp Dio REST Client**: Thay thế Mock Repositories bằng API Client kết nối Backend FastAPI (gửi các requests xác nhận an toàn, báo giả, cập nhật cấu hình khu vực).
2. **WebSocket Client**: Lắng nghe real-time stream sự kiện té ngã từ Backend để đẩy thông báo lên màn hình lập tức thay vì poll data.
3. **FCM (Firebase Cloud Messaging)**: Tích hợp thông báo đẩy nền khi ứng dụng đang đóng hoặc chạy ẩn.
4. **MJPEG / RTSP Stream Viewer**: Thay thế `SnapshotFallback` bằng thư viện phát video trực tiếp cho camera khi vào Live View.
5. **Backend Audit Trail Persistence**: Đồng bộ toàn bộ lịch sử thao tác của người dùng về cơ sở dữ liệu Backend.

---

## 7. Lịch sử Git Commits trên nhánh `feature/flutter-ui`

- `9b758ef` - `test(integration): assert immediate needsHelp status right after contact selection`
- `552ccc8` - `docs: update BAO_CAO_UI.md with exact test metrics and review outcome`
- `fd871d0` - `fix(review): update emergency flow test steps and accessibility semantics`
- `4f65793` - `feat: complete fall detection Flutter UI`
- `82cdef0` - `test: add loading button, successful link navigation, keyboard-safe layout, and logout redirect tests`
- `305555f` - `feat: build household linking, settings screens, and router redirect wiring`
- `c5f12fd` - `test: add widget test verifying multi-contact audit timeline display name resolution and distinct entries`
- `c995c68` - `refactor: map contactTarget IDs to human-readable names in EventDetail audit timeline`
- `5cf24c7` - `feat: implement event history and event detail screens`
- `38a5ee6` - `fix: filter current user in emergency sheet and assert 3 cards remain interactive after sheet dismiss`
