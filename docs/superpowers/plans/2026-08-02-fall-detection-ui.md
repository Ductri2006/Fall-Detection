# Fall Detection Flutter UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (- [ ]) syntax for tracking.

**Goal:** Xây dựng Flutter companion app hoàn chỉnh gồm 7 màn hình, mock repositories, luồng cảnh báo pending/needsHelp/confirmedSafe/falseAlarm, audit log nguyên tử và giao diện Warm Guardian đã duyệt.

**Architecture:** Ứng dụng dùng feature-first structure, flutter_riverpod không code generation, go_router với StatefulShellRoute và repository stream làm nguồn dữ liệu gốc. EventController chỉ điều phối mutation/busy state; màn hình đọc provider phái sinh để tránh logic trình bày phình to.

**Tech Stack:** Flutter 3.44.8, Dart 3.12.2, Material 3, flutter_riverpod, go_router, intl, url_launcher, flutter_test, integration_test.

---

## Execution notes

- Đọc design spec trước mỗi task: docs/superpowers/specs/2026-08-02-fall-detection-ui-design.md.
- Dùng superpowers:test-driven-development cho mọi model, repository, provider và widget behavior.
- Agent làm UI phải đọc và áp dụng emil-design-eng; agent làm motion/sheet phải đọc thêm apple-design.
- Không agent nào đồng thời sửa pubspec.yaml, lib/app/router/app_router.dart hoặc lib/features/events/application/event_controller.dart.
- Sau Task 7, Task 8-13 có thể chia cho sub-agent theo quyền sở hữu file đã ghi, nhưng merge/review lần lượt.
- Mỗi commit chỉ chứa file thuộc task hiện tại.

## Target file map

~~~text
lib/
├── main.dart
├── app/
│   ├── app.dart
│   ├── bootstrap/app_providers.dart
│   └── router/app_router.dart
├── core/
│   ├── theme/app_colors.dart
│   ├── theme/app_spacing.dart
│   ├── theme/app_text_styles.dart
│   ├── theme/app_theme.dart
│   ├── widgets/app_async_view.dart
│   ├── widgets/empty_state.dart
│   └── widgets/snapshot_fallback.dart
└── features/
    ├── household/
    │   ├── domain/household_member.dart
    │   ├── data/household_repository.dart
    │   ├── data/mock_household_repository.dart
    │   ├── application/household_providers.dart
    │   └── presentation/link_household_screen.dart
    ├── home/presentation/home_screen.dart
    ├── cameras/
    │   ├── domain/camera.dart
    │   ├── data/camera_repository.dart
    │   ├── data/mock_camera_repository.dart
    │   ├── application/camera_providers.dart
    │   ├── presentation/camera_list_screen.dart
    │   ├── presentation/live_view_screen.dart
    │   └── presentation/widgets/camera_card.dart
    ├── events/
    │   ├── domain/fall_event.dart
    │   ├── domain/fall_event_action.dart
    │   ├── data/event_repository.dart
    │   ├── data/mock_event_repository.dart
    │   ├── application/event_controller.dart
    │   ├── application/event_providers.dart
    │   ├── presentation/event_history_screen.dart
    │   ├── presentation/event_detail_screen.dart
    │   └── presentation/widgets/
    │       ├── active_alert_banner.dart
    │       ├── decision_cards.dart
    │       ├── emergency_contact_sheet.dart
    │       ├── event_list_item.dart
    │       └── status_badge.dart
    └── settings/presentation/settings_screen.dart

test/
├── core/theme/app_colors_test.dart
├── features/events/domain/fall_event_test.dart
├── features/events/data/mock_event_repository_test.dart
├── features/events/application/event_providers_test.dart
├── features/home/presentation/home_screen_test.dart
├── features/cameras/presentation/camera_list_screen_test.dart
├── features/cameras/presentation/live_view_screen_test.dart
├── features/events/presentation/event_history_screen_test.dart
├── features/events/presentation/event_detail_screen_test.dart
├── features/household/presentation/link_household_screen_test.dart
├── features/settings/presentation/settings_screen_test.dart
└── app/router/app_router_test.dart

integration_test/
└── alert_flow_test.dart
~~~

### Task 1: Scaffold Flutter project and dependencies

**Ownership:** Foundation agent only.

**Files:**
- Create: Flutter scaffold at repository root
- Modify: pubspec.yaml
- Replace later: lib/main.dart, test/widget_test.dart

- [ ] **Step 1: Scaffold only Android and iOS targets**

Run:

~~~powershell
flutter create --project-name fall_detection_app --org com.ductri --platforms=android,ios .
~~~

Expected: Flutter creates pubspec.yaml, android/, ios/, lib/main.dart and test/widget_test.dart without overwriting docs/.

- [ ] **Step 2: Add runtime dependencies through Flutter tooling**

Run:

~~~powershell
flutter pub add flutter_riverpod go_router intl url_launcher
~~~

Expected: pubspec.yaml contains the four packages and flutter pub get succeeds.

- [ ] **Step 3: Confirm SDK and generated project health**

Run:

~~~powershell
flutter --version
flutter analyze
flutter test
~~~

Expected: Flutter 3.44.8, no analyzer errors, generated counter test passes.

- [ ] **Step 4: Commit scaffold**

Run:

~~~powershell
git add pubspec.yaml pubspec.lock analysis_options.yaml lib test android ios
git commit -m "chore: scaffold Flutter mobile app"
~~~

Expected: one scaffold commit; docs commits remain unchanged.

### Task 2: Lock Warm Guardian theme and accessible tokens

**Ownership:** Foundation agent.

**Files:**
- Create: lib/core/theme/app_colors.dart
- Create: lib/core/theme/app_spacing.dart
- Create: lib/core/theme/app_text_styles.dart
- Create: lib/core/theme/app_theme.dart
- Create: test/core/theme/app_colors_test.dart

- [ ] **Step 1: Write failing contrast tests**

Create test/core/theme/app_colors_test.dart:

~~~dart
import 'dart:math' as math;
import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

double _linear(double channel) {
  final value = channel / 255;
  return value <= 0.04045
      ? value / 12.92
      : math.pow((value + 0.055) / 1.055, 2.4).toDouble();
}

double _luminance(Color color) {
  return 0.2126 * _linear(color.r * 255) +
      0.7152 * _linear(color.g * 255) +
      0.0722 * _linear(color.b * 255);
}

double _contrast(Color a, Color b) {
  final l1 = _luminance(a);
  final l2 = _luminance(b);
  final light = l1 > l2 ? l1 : l2;
  final dark = l1 > l2 ? l2 : l1;
  return (light + 0.05) / (dark + 0.05);
}

void main() {
  test('status ink colors meet AA on their surfaces', () {
    expect(_contrast(AppColors.redInk, AppColors.redSurfacePending), greaterThanOrEqualTo(4.5));
    expect(_contrast(AppColors.redInk, AppColors.redSurfaceHelp), greaterThanOrEqualTo(4.5));
    expect(_contrast(AppColors.amberInk, AppColors.amberSurface), greaterThanOrEqualTo(4.5));
    expect(_contrast(AppColors.greenInk, AppColors.greenSurface), greaterThanOrEqualTo(4.5));
    expect(_contrast(AppColors.grayInk, AppColors.graySurface), greaterThanOrEqualTo(4.5));
  });

  test('status accents meet non-text contrast on surfaces', () {
    expect(_contrast(AppColors.redAccent, AppColors.redSurfaceHelp), greaterThanOrEqualTo(3));
    expect(_contrast(AppColors.amberAccent, AppColors.amberSurface), greaterThanOrEqualTo(3));
    expect(_contrast(AppColors.greenAccent, AppColors.greenSurface), greaterThanOrEqualTo(3));
    expect(_contrast(AppColors.grayAccent, AppColors.graySurface), greaterThanOrEqualTo(3));
  });

  test('filled action colors support white text', () {
    expect(_contrast(Colors.white, AppColors.primaryAction), greaterThanOrEqualTo(4.5));
    expect(_contrast(Colors.white, AppColors.redAccent), greaterThanOrEqualTo(4.5));
  });
}
~~~

- [ ] **Step 2: Run the test and verify missing token failure**

Run:

~~~powershell
flutter test test/core/theme/app_colors_test.dart
~~~

Expected: FAIL because AppColors does not exist.

- [ ] **Step 3: Implement exact approved color tokens**

Create lib/core/theme/app_colors.dart:

~~~dart
import 'package:flutter/material.dart';

abstract final class AppColors {
  static const primaryTeal = Color(0xFF0D9488);
  static const primaryAction = Color(0xFF0F766E);
  static const canvas = Color(0xFFF8FAFC);
  static const warmCanvas = Color(0xFFFBFAF6);
  static const surface = Color(0xFFFFFFFF);
  static const textPrimary = Color(0xFF0F172A);
  static const textSecondary = Color(0xFF64748B);

  static const redSurfacePending = Color(0xFFFFF7F7);
  static const redSurfaceHelp = Color(0xFFFEE2E2);
  static const redInk = Color(0xFF991B1B);
  static const redAccent = Color(0xFFDC2626);

  static const amberSurface = Color(0xFFFEF3C7);
  static const amberInk = Color(0xFF92400E);
  static const amberAccent = Color(0xFFB45309);

  static const greenSurface = Color(0xFFDCFCE7);
  static const greenInk = Color(0xFF166534);
  static const greenAccent = Color(0xFF15803D);

  static const graySurface = Color(0xFFE2E8F0);
  static const grayInk = Color(0xFF475569);
  static const grayAccent = Color(0xFF64748B);
  static const grayMuted = Color(0xFF94A3B8);
}
~~~

- [ ] **Step 4: Add spacing, typography and theme**

Create lib/core/theme/app_spacing.dart:

~~~dart
abstract final class AppSpacing {
  static const x1 = 8.0;
  static const x2 = 16.0;
  static const x3 = 24.0;
  static const x4 = 32.0;
  static const cardRadius = 20.0;
  static const controlRadius = 14.0;
  static const minTouchTarget = 48.0;
  static const emergencyTouchTarget = 54.0;
}
~~~

Create lib/core/theme/app_text_styles.dart:

~~~dart
import 'package:flutter/material.dart';

abstract final class AppTextStyles {
  static const screenTitle = TextStyle(fontSize: 22, fontWeight: FontWeight.w600, height: 1.2);
  static const cardTitle = TextStyle(fontSize: 16, fontWeight: FontWeight.w600, height: 1.3);
  static const body = TextStyle(fontSize: 16, fontWeight: FontWeight.w400, height: 1.5);
  static const supporting = TextStyle(fontSize: 14, fontWeight: FontWeight.w400, height: 1.4);
  static const label = TextStyle(fontSize: 13, fontWeight: FontWeight.w600, height: 1.3);
}
~~~

Create lib/core/theme/app_theme.dart:

~~~dart
import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:fall_detection_app/core/theme/app_spacing.dart';
import 'package:flutter/material.dart';

abstract final class AppTheme {
  static ThemeData light() {
    final scheme = ColorScheme.fromSeed(
      seedColor: AppColors.primaryTeal,
      brightness: Brightness.light,
      surface: AppColors.surface,
    ).copyWith(
      primary: AppColors.primaryAction,
      onPrimary: Colors.white,
      error: AppColors.redAccent,
      onError: Colors.white,
    );

    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: AppColors.warmCanvas,
      cardTheme: const CardThemeData(
        color: AppColors.surface,
        elevation: 1,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.all(Radius.circular(AppSpacing.cardRadius)),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size.fromHeight(AppSpacing.minTouchTarget),
          backgroundColor: AppColors.primaryAction,
          foregroundColor: Colors.white,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(AppSpacing.controlRadius),
          ),
        ),
      ),
    );
  }
}
~~~

- [ ] **Step 5: Run theme tests and analyzer**

Run:

~~~powershell
flutter test test/core/theme/app_colors_test.dart
flutter analyze
~~~

Expected: all contrast tests pass and analyzer reports no errors.

- [ ] **Step 6: Commit theme**

Run:

~~~powershell
git add lib/core/theme test/core/theme
git commit -m "feat: add accessible Warm Guardian theme"
~~~

### Task 3: Define domain models and enums

**Ownership:** Foundation agent.

**Files:**
- Create: lib/features/cameras/domain/camera.dart
- Create: lib/features/events/domain/fall_event.dart
- Create: lib/features/events/domain/fall_event_action.dart
- Create: lib/features/household/domain/household_member.dart
- Create: test/features/events/domain/fall_event_test.dart

- [ ] **Step 1: Write failing enum and copy tests**

Create test/features/events/domain/fall_event_test.dart:

~~~dart
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('FallEvent copyWith changes only requested fields', () {
    final event = FallEvent(
      eventId: 'evt_001',
      cameraId: 'cam_02',
      zoneName: 'Phòng tắm',
      timestamp: DateTime(2026, 8, 2, 14, 30),
      confidence: 0.92,
      verified: true,
      snapshotAssetPath: 'assets/mock/bathroom.png',
      status: FallEventStatus.pending,
    );

    final updated = event.copyWith(status: FallEventStatus.needsHelp);

    expect(updated.status, FallEventStatus.needsHelp);
    expect(updated.eventId, event.eventId);
    expect(updated.cameraId, event.cameraId);
  });

  test('status labels are explicit Vietnamese copy', () {
    expect(FallEventStatus.pending.label, 'Đang chờ kiểm tra');
    expect(FallEventStatus.needsHelp.label, 'Cần trợ giúp');
    expect(FallEventStatus.confirmedSafe.label, 'Đã xác nhận an toàn');
    expect(FallEventStatus.falseAlarm.label, 'Báo giả');
  });
}
~~~

- [ ] **Step 2: Run test to verify missing models**

Run:

~~~powershell
flutter test test/features/events/domain/fall_event_test.dart
~~~

Expected: FAIL because domain files do not exist.

- [ ] **Step 3: Implement camera and household models**

Create lib/features/cameras/domain/camera.dart:

~~~dart
enum CameraStatus { online, offline }

class Camera {
  const Camera({
    required this.cameraId,
    required this.name,
    required this.zoneId,
    required this.zoneName,
    required this.isRestrictedZone,
    required this.status,
    this.lastSnapshotAssetPath,
    this.lastSnapshotAt,
  });

  final String cameraId;
  final String name;
  final String zoneId;
  final String zoneName;
  final bool isRestrictedZone;
  final CameraStatus status;
  final String? lastSnapshotAssetPath;
  final DateTime? lastSnapshotAt;
}
~~~

Create lib/features/household/domain/household_member.dart:

~~~dart
enum HouseholdRole { owner, member }

class HouseholdMember {
  const HouseholdMember({
    required this.userId,
    required this.name,
    required this.role,
    required this.phoneNumber,
    required this.canReceiveEmergencyCalls,
    required this.zoneNotificationPrefs,
  });

  final String userId;
  final String name;
  final HouseholdRole role;
  final String phoneNumber;
  final bool canReceiveEmergencyCalls;
  final Map<String, bool> zoneNotificationPrefs;
}
~~~

- [ ] **Step 4: Implement event and audit models**

Create lib/features/events/domain/fall_event.dart:

~~~dart
enum FallEventStatus { pending, confirmedSafe, needsHelp, falseAlarm }

extension FallEventStatusLabel on FallEventStatus {
  String get label => switch (this) {
        FallEventStatus.pending => 'Đang chờ kiểm tra',
        FallEventStatus.confirmedSafe => 'Đã xác nhận an toàn',
        FallEventStatus.needsHelp => 'Cần trợ giúp',
        FallEventStatus.falseAlarm => 'Báo giả',
      };
}

class FallEvent {
  const FallEvent({
    required this.eventId,
    required this.cameraId,
    required this.zoneName,
    required this.timestamp,
    required this.confidence,
    required this.verified,
    required this.snapshotAssetPath,
    required this.status,
  });

  final String eventId;
  final String cameraId;
  final String zoneName;
  final DateTime timestamp;
  final double confidence;
  final bool verified;
  final String snapshotAssetPath;
  final FallEventStatus status;

  FallEvent copyWith({FallEventStatus? status}) => FallEvent(
        eventId: eventId,
        cameraId: cameraId,
        zoneName: zoneName,
        timestamp: timestamp,
        confidence: confidence,
        verified: verified,
        snapshotAssetPath: snapshotAssetPath,
        status: status ?? this.status,
      );
}
~~~

Create lib/features/events/domain/fall_event_action.dart:

~~~dart
enum FallEventActionType {
  markedNeedsHelp,
  contactSelected,
  dialerOpened,
  contactOutcomeRecorded,
  confirmedSafe,
  falseAlarm,
  undidDirectConfirmedSafe,
}

enum ContactOutcome { reached, notReached }

class FallEventAction {
  const FallEventAction({
    required this.actionId,
    required this.eventId,
    required this.type,
    required this.actorId,
    required this.timestamp,
    this.contactTarget,
    this.contactOutcome,
  });

  final String actionId;
  final String eventId;
  final FallEventActionType type;
  final String actorId;
  final DateTime timestamp;
  final String? contactTarget;
  final ContactOutcome? contactOutcome;
}
~~~

- [ ] **Step 5: Run model tests**

Run:

~~~powershell
flutter test test/features/events/domain/fall_event_test.dart
flutter analyze
~~~

Expected: tests pass, no analyzer errors.

- [ ] **Step 6: Commit models**

Run:

~~~powershell
git add lib/features/*/domain test/features/events/domain
git commit -m "feat: add camera household and event domain models"
~~~

### Task 4: Define repository contracts and deterministic mock data

**Ownership:** Foundation agent. No screen agent starts before this task is merged.

**Files:**
- Create: lib/features/cameras/data/camera_repository.dart
- Create: lib/features/events/data/event_repository.dart
- Create: lib/features/household/data/household_repository.dart
- Create: lib/app/bootstrap/app_providers.dart
- Create: lib/features/cameras/data/mock_camera_repository.dart
- Create: lib/features/household/data/mock_household_repository.dart

- [ ] **Step 1: Define repository interfaces**

Create lib/features/cameras/data/camera_repository.dart:

~~~dart
import 'package:fall_detection_app/features/cameras/domain/camera.dart';

abstract interface class CameraRepository {
  Stream<List<Camera>> watchCameras();
  Future<Camera?> getCameraById(String cameraId);
}
~~~

Create lib/features/household/data/household_repository.dart:

~~~dart
import 'package:fall_detection_app/features/household/domain/household_member.dart';

abstract interface class HouseholdRepository {
  Stream<bool> watchLinkedState();
  Stream<List<HouseholdMember>> watchMembers();
  Future<void> linkWithPhone(String phoneNumber);
  Future<void> updateZonePreference(String userId, String zoneId, bool enabled);
  Future<void> unlink();
}
~~~

Create lib/features/events/data/event_repository.dart:

~~~dart
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/domain/fall_event_action.dart';

abstract interface class EventRepository {
  Stream<List<FallEvent>> watchEvents();
  Stream<List<FallEventAction>> watchActions(String eventId);
  Future<FallEvent?> getEventById(String eventId);
  Future<FallEvent> confirmSafeFromPending(String eventId, String actorId);
  Future<FallEvent> markNeedsHelpAndSelectContact(String eventId, String actorId, String target);
  Future<void> recordContactSelected(String eventId, String actorId, String target);
  Future<void> recordDialerOpened(String eventId, String actorId, String target);
  Future<void> recordContactOutcome(
    String eventId,
    String actorId,
    String target,
    ContactOutcome outcome,
  );
  Future<FallEvent> markFalseAlarm(String eventId, String actorId);
  Future<FallEvent> confirmSafeAfterHelp(String eventId, String actorId);
  Future<FallEvent> undoDirectConfirmedSafe(String eventId, String actorId);
}
~~~

- [ ] **Step 2: Implement mock camera repository with one offline high-risk zone**

Create lib/features/cameras/data/mock_camera_repository.dart with five immutable cameras:

~~~dart
import 'dart:async';
import 'package:fall_detection_app/features/cameras/data/camera_repository.dart';
import 'package:fall_detection_app/features/cameras/domain/camera.dart';

class MockCameraRepository implements CameraRepository {
  MockCameraRepository()
      : _cameras = [
          Camera(cameraId: 'cam_01', name: 'Camera phòng ngủ', zoneId: 'zone_bedroom', zoneName: 'Phòng ngủ', isRestrictedZone: true, status: CameraStatus.online, lastSnapshotAt: DateTime(2026, 8, 2, 14, 29)),
          Camera(cameraId: 'cam_02', name: 'Camera phòng tắm', zoneId: 'zone_bathroom', zoneName: 'Phòng tắm', isRestrictedZone: true, status: CameraStatus.online, lastSnapshotAt: DateTime(2026, 8, 2, 14, 30)),
          Camera(cameraId: 'cam_03', name: 'Camera cầu thang', zoneId: 'zone_stairs', zoneName: 'Cầu thang', isRestrictedZone: true, status: CameraStatus.offline, lastSnapshotAt: DateTime(2026, 8, 2, 14, 28)),
          Camera(cameraId: 'cam_04', name: 'Camera phòng khách', zoneId: 'zone_living', zoneName: 'Phòng khách', isRestrictedZone: false, status: CameraStatus.online, lastSnapshotAt: DateTime(2026, 8, 2, 14, 30)),
          Camera(cameraId: 'cam_05', name: 'Camera hành lang', zoneId: 'zone_hall', zoneName: 'Hành lang', isRestrictedZone: false, status: CameraStatus.online, lastSnapshotAt: DateTime(2026, 8, 2, 14, 29)),
        ];

  final List<Camera> _cameras;

  @override
  Stream<List<Camera>> watchCameras() async* {
    await Future<void>.delayed(const Duration(milliseconds: 250));
    yield List.unmodifiable(_cameras);
  }

  @override
  Future<Camera?> getCameraById(String cameraId) async {
    for (final camera in _cameras) {
      if (camera.cameraId == cameraId) return camera;
    }
    return null;
  }
}
~~~

- [ ] **Step 3: Implement linked household mock**

Create lib/features/household/data/mock_household_repository.dart with default linked state true, current user user_current, and two callable family members. linked = true is intentional so the demo/smoke run opens directly on Home. Link Household remains fully covered by its own widget tests and can be reached after mock logout or a repository override. Use broadcast StreamControllers and emit a new immutable list after each preference update.

- [ ] **Step 4: Wire repository providers**

Create lib/app/bootstrap/app_providers.dart:

~~~dart
import 'package:fall_detection_app/features/cameras/data/camera_repository.dart';
import 'package:fall_detection_app/features/cameras/data/mock_camera_repository.dart';
import 'package:fall_detection_app/features/events/data/event_repository.dart';
import 'package:fall_detection_app/features/household/data/household_repository.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

final cameraRepositoryProvider = Provider<CameraRepository>((ref) => MockCameraRepository());
final householdRepositoryProvider = Provider<HouseholdRepository>((ref) => MockHouseholdRepository());
final eventRepositoryProvider = Provider<EventRepository>(
  (ref) => throw StateError('EventRepository is provided after MockEventRepository is implemented.'),
);
~~~

- [ ] **Step 5: Analyze contracts**

Run:

~~~powershell
dart format lib/app/bootstrap lib/features/cameras/data lib/features/household/data lib/features/events/data
flutter analyze
~~~

Expected: no errors.

- [ ] **Step 6: Commit repository contracts and basic mocks**

Run:

~~~powershell
git add lib/app/bootstrap lib/features/*/data
git commit -m "feat: add repository contracts and base mocks"
~~~

### Task 5: Implement atomic MockEventRepository

**Ownership:** Event foundation agent only.

**Files:**
- Create: lib/features/events/data/mock_event_repository.dart
- Create: test/features/events/data/mock_event_repository_test.dart
- Modify: lib/app/bootstrap/app_providers.dart

- [ ] **Step 1: Write failing atomic mutation tests**

Create test/features/events/data/mock_event_repository_test.dart with tests that assert:

~~~dart
test('first contact selection writes status and both actions atomically', () async {
  final repository = MockEventRepository();
  final event = await repository.markNeedsHelpAndSelectContact('evt_001', 'user_current', 'user_minh');
  final actions = await repository.watchActions('evt_001').first;

  expect(event.status, FallEventStatus.needsHelp);
  expect(actions.map((action) => action.type), containsAll([
    FallEventActionType.markedNeedsHelp,
    FallEventActionType.contactSelected,
  ]));
});

test('later contact selection does not repeat markedNeedsHelp', () async {
  final repository = MockEventRepository();
  await repository.markNeedsHelpAndSelectContact('evt_001', 'user_current', 'user_minh');
  await repository.recordContactSelected('evt_001', 'user_current', '115');
  final actions = await repository.watchActions('evt_001').first;

  expect(actions.where((action) => action.type == FallEventActionType.markedNeedsHelp), hasLength(1));
  expect(actions.where((action) => action.type == FallEventActionType.contactSelected), hasLength(2));
});

test('not reached outcome keeps needsHelp', () async {
  final repository = MockEventRepository();
  await repository.markNeedsHelpAndSelectContact('evt_001', 'user_current', 'user_minh');
  await repository.recordContactOutcome(
    'evt_001',
    'user_current',
    'user_minh',
    ContactOutcome.notReached,
  );

  expect((await repository.getEventById('evt_001'))!.status, FallEventStatus.needsHelp);
});

test('undo is rejected after needsHelp resolution', () async {
  final repository = MockEventRepository();
  await repository.markNeedsHelpAndSelectContact('evt_001', 'user_current', '115');
  await repository.confirmSafeAfterHelp('evt_001', 'user_current');

  await expectLater(
    repository.undoDirectConfirmedSafe('evt_001', 'user_current'),
    throwsStateError,
  );
});
~~~

- [ ] **Step 2: Run failing repository tests**

Run:

~~~powershell
flutter test test/features/events/data/mock_event_repository_test.dart
~~~

Expected: FAIL because MockEventRepository is missing.

- [ ] **Step 3: Implement deterministic events and action storage**

Create MockEventRepository with:

- Eight events covering pending, needsHelp, confirmedSafe and falseAlarm.
- Map<String, List<FallEventAction>> _actions.
- Broadcast controllers for event list and each event action list.
- Private _requireEvent(eventId) and _replaceEvent(updated).
- Private _appendAction(action).
- Status methods that validate the source state before synchronously replacing status and appending required actions.
- First-contact method appends markedNeedsHelp and contactSelected before emitting the updated event/action streams.
- Direct safe stores the previous pending transition so undo is allowed only for that exact path.

Use an incrementing integer for deterministic action IDs: action_001, action_002.

- [ ] **Step 4: Replace temporary event provider**

Modify lib/app/bootstrap/app_providers.dart:

~~~dart
final eventRepositoryProvider = Provider<EventRepository>(
  (ref) => MockEventRepository(),
);
~~~

Add the MockEventRepository import.

- [ ] **Step 5: Run repository tests and all domain tests**

Run:

~~~powershell
dart format lib/features/events/data lib/app/bootstrap test/features/events/data
flutter test test/features/events
flutter analyze
~~~

Expected: all event tests pass; no analyzer errors.

- [ ] **Step 6: Commit atomic event mock**

Run:

~~~powershell
git add lib/features/events/data lib/app/bootstrap test/features/events/data
git commit -m "feat: add atomic mock event repository"
~~~

### Task 6: Add canonical streams, controller and derived providers

**Ownership:** Event foundation agent only.

**Files:**
- Create: lib/features/events/application/event_controller.dart
- Create: lib/features/events/application/event_providers.dart
- Create: lib/features/cameras/application/camera_providers.dart
- Create: lib/features/household/application/household_providers.dart
- Create: test/features/events/application/event_providers_test.dart

- [ ] **Step 1: Write provider behavior tests**

Create tests for:

- activeEventsProvider orders needsHelp before pending.
- eventByIdProvider returns the requested route ID.
- pendingEventForCameraProvider returns newest pending event for camera.
- eventHistoryProvider applies zone and date filter without mutating source events.
- EventController exposes busyEventIds during a mutation and clears it on success/failure.

Use ProviderContainer with repositoryProvider overrides.

- [ ] **Step 2: Run tests and verify missing providers**

Run:

~~~powershell
flutter test test/features/events/application/event_providers_test.dart
~~~

Expected: FAIL because providers do not exist.

- [ ] **Step 3: Implement raw streams and derived providers**

Create lib/features/events/application/event_providers.dart:

~~~dart
import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

final eventsProvider = StreamProvider<List<FallEvent>>(
  (ref) => ref.watch(eventRepositoryProvider).watchEvents(),
);

final activeEventsProvider = Provider<AsyncValue<List<FallEvent>>>((ref) {
  return ref.watch(eventsProvider).whenData((events) {
    final active = events.where((event) =>
        event.status == FallEventStatus.pending ||
        event.status == FallEventStatus.needsHelp).toList();
    active.sort((a, b) {
      if (a.status != b.status) {
        return a.status == FallEventStatus.needsHelp ? -1 : 1;
      }
      return b.timestamp.compareTo(a.timestamp);
    });
    return active;
  });
});

FallEvent? _findEventById(List<FallEvent> events, String id) {
  for (final event in events) {
    if (event.eventId == id) return event;
  }
  return null;
}

final eventByIdProvider = Provider.family<AsyncValue<FallEvent?>, String>((ref, id) {
  return ref.watch(eventsProvider).whenData((events) => _findEventById(events, id));
});

final pendingEventForCameraProvider =
    Provider.family<AsyncValue<FallEvent?>, String>((ref, cameraId) {
  return ref.watch(eventsProvider).whenData((events) {
    final pending = events
        .where((event) =>
            event.cameraId == cameraId &&
            event.status == FallEventStatus.pending)
        .toList()
      ..sort((a, b) => b.timestamp.compareTo(a.timestamp));
    return pending.isEmpty ? null : pending.first;
  });
});
~~~

Define EventHistoryFilter and eventHistoryFilterProvider, then eventHistoryProvider with exact zone/time filtering.

- [ ] **Step 4: Implement EventController as mutation coordinator**

EventController state is Set<String> busyEventIds. Each method wraps one repository intent, inserts eventId before await and removes it in finally. It does not sort, filter or own a copy of the event list.

Methods:

~~~text
confirmSafeFromPending
markNeedsHelpAndSelectContact
markFalseAlarm
confirmSafeAfterHelp
recordContactSelected
recordDialerOpened
recordContactOutcome
undoDirectConfirmedSafe
~~~

- [ ] **Step 5: Add camera and household stream providers**

cameraProviders exposes camerasProvider and cameraByIdProvider. householdProviders exposes householdLinkedProvider and householdMembersProvider.

- [ ] **Step 6: Run tests**

Run:

~~~powershell
dart format lib/features/*/application test/features/events/application
flutter test test/features/events/application/event_providers_test.dart
flutter analyze
~~~

Expected: provider tests pass and EventController contains no presentation filtering.

- [ ] **Step 7: Commit providers**

Run:

~~~powershell
git add lib/features/*/application test/features/events/application
git commit -m "feat: add canonical streams and derived providers"
~~~

### Task 7: Build app shell and router skeleton

**Ownership:** Foundation/router agent only.

**Files:**
- Replace: lib/main.dart
- Create: lib/app/app.dart
- Create: lib/app/router/app_router.dart
- Create: lib/core/widgets/empty_state.dart
- Create: temporary route stubs only where required for compilation
- Replace: test/widget_test.dart
- Create: test/app/router/app_router_test.dart

- [ ] **Step 1: Write router tests**

Tests must assert:

- /home, /cameras, /events and /settings render the bottom navigation shell.
- /cameras/cam_02/live and /events/evt_001 do not render bottom navigation.
- Unknown event/camera IDs render a clear not-found state.
- Linked-state false redirects to /link-household.
- A direct /events/evt_001 deep link can build from URI without extra objects.

- [ ] **Step 2: Implement MaterialApp.router and ProviderScope**

lib/main.dart:

~~~dart
import 'package:fall_detection_app/app/app.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

void main() {
  runApp(const ProviderScope(child: FallDetectionApp()));
}
~~~

lib/app/app.dart:

~~~dart
import 'package:fall_detection_app/app/router/app_router.dart';
import 'package:fall_detection_app/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

class FallDetectionApp extends ConsumerWidget {
  const FallDetectionApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return MaterialApp.router(
      debugShowCheckedModeBanner: false,
      title: 'Fall Detection',
      theme: AppTheme.light(),
      routerConfig: ref.watch(appRouterProvider),
    );
  }
}
~~~

- [ ] **Step 3: Implement StatefulShellRoute**

Create app_router.dart with root navigator key, four branch navigator keys, named routes and an AppShell containing NavigationBar. Use NoTransitionPage for the four main branches. Live/detail routes use normal MaterialPage behavior and live outside the shell.

- [ ] **Step 4: Add temporary compile-safe screens**

Create minimal screen files with correct class names and constructor parameters. Each returns Scaffold with the approved screen title only. These are temporary compile scaffolds and are replaced task-by-task; no mock business logic belongs in them.

- [ ] **Step 5: Run router and smoke tests**

Run:

~~~powershell
flutter test test/app/router/app_router_test.dart
flutter test test/widget_test.dart
flutter analyze
~~~

Expected: routes compile, shell visibility tests pass, no analyzer errors.

- [ ] **Step 6: Commit shell/router**

Run:

~~~powershell
git add lib/main.dart lib/app lib/core/widgets test/app test/widget_test.dart lib/features
git commit -m "feat: add app shell and route skeleton"
~~~

### Task 8: Build shared Warm Guardian components

**Ownership:** Shared UI agent. Must use emil-design-eng.

**Files:**
- Create: lib/core/widgets/app_async_view.dart
- Create: lib/core/widgets/empty_state.dart
- Create: lib/core/widgets/snapshot_fallback.dart
- Create: lib/features/events/presentation/widgets/status_badge.dart
- Create: lib/features/events/presentation/widgets/active_alert_banner.dart
- Create: lib/features/cameras/presentation/widgets/camera_card.dart
- Create widget tests next to owning feature tests

- [ ] **Step 1: Write widget tests for semantics and colors**

Assert:

- StatusBadge exposes status text and icon semantics.
- pending badge uses amber in History/Detail context.
- ActiveAlertBanner pending uses redSurfacePending plus 6dp redAccent left border.
- needsHelp uses redSurfaceHelp plus the same border.
- CameraCard offline says Mất kết nối, includes zone name and never renders a green status marker.
- A high-risk offline camera exposes Khu vực nguy hiểm in semantics.

- [ ] **Step 2: Run widget tests to verify failures**

Run the exact test files created for status_badge, active_alert_banner and camera_card.

Expected: FAIL because widgets are missing.

- [ ] **Step 3: Implement StatusBadge and ActiveAlertBanner**

StatusBadge accepts FallEventStatus and a bool reviewContext. pending with reviewContext true uses amber tokens; active Home banner is a separate component and always uses red pending/help surfaces.

ActiveAlertBanner constructor:

~~~dart
const ActiveAlertBanner({
  required FallEvent event,
  required VoidCallback onPressed,
  super.key,
});
~~~

Copy:

- pending: Phát hiện té ngã tại {zone}; Kiểm tra ngay.
- needsHelp: Đang cần hỗ trợ tại {zone}; Xử lý khẩn cấp.

- [ ] **Step 4: Implement CameraCard and async/empty widgets**

CameraCard supports compact grid and list layouts, explicit last snapshot time, restricted-zone badge and offline note Kiểm tra nguồn điện. Use LayoutBuilder/text scale to avoid fixed height overflow.

- [ ] **Step 5: Run tests and commit**

Run:

~~~powershell
dart format lib/core/widgets lib/features/*/presentation/widgets test
flutter test
flutter analyze
git add lib/core/widgets lib/features/*/presentation/widgets test
git commit -m "feat: add accessible Warm Guardian components"
~~~

Expected: all current tests pass.

### Task 9: Implement Home screen

**Ownership:** Home agent. Must use emil-design-eng and the selected Warm Guardian prototype as visual reference.

**Files:**
- Replace: lib/features/home/presentation/home_screen.dart
- Create: test/features/home/presentation/home_screen_test.dart

- [ ] **Step 1: Write Home behavior tests**

Cover:

- pending Home banner uses red active-alert language.
- needsHelp sorts above pending and shows Xử lý khẩn cấp.
- health summary says 3/4 camera hoạt động and 1 camera mất kết nối — Cầu thang.
- offline camera card is explicit.
- width 320 or text scale 2.0 uses one camera column without overflow.
- tapping banner routes to Live View with cameraId and eventId.
- tapping Xem tất cả routes to /cameras.

- [ ] **Step 2: Run Home tests and verify failure**

Run:

~~~powershell
flutter test test/features/home/presentation/home_screen_test.dart
~~~

Expected: FAIL because Home is still a route stub.

- [ ] **Step 3: Implement Home hierarchy**

Use CustomScrollView with:

1. household header and active-event count badge.
2. ActiveAlertBanner for the first active event.
3. health summary that joins all offline zone names.
4. responsive camera section.
5. Xem tất cả action.

Do not put snapshot imagery inside the alert banner. Use AnimatedSwitcher only for short crossfade and respect MediaQuery.disableAnimations.

- [ ] **Step 4: Run Home tests at required sizes**

Run:

~~~powershell
flutter test test/features/home/presentation/home_screen_test.dart
flutter analyze
~~~

Expected: all Home tests pass, no overflow exceptions.

- [ ] **Step 5: Commit Home**

Run:

~~~powershell
git add lib/features/home test/features/home
git commit -m "feat: build Warm Guardian home dashboard"
~~~

### Task 10: Implement Camera List and Live View base states

**Ownership:** Camera agent. Must use emil-design-eng.

**Files:**
- Replace: lib/features/cameras/presentation/camera_list_screen.dart
- Replace: lib/features/cameras/presentation/live_view_screen.dart
- Create: test/features/cameras/presentation/camera_list_screen_test.dart
- Create: test/features/cameras/presentation/live_view_screen_test.dart

- [ ] **Step 1: Write Camera List async-state tests**

Assert loading, repository error with retry, no-camera empty state, list content, restricted-zone badge and offline copy.

- [ ] **Step 2: Implement Camera List**

Use AppAsyncView around camerasProvider. Use one-column list below 360dp/large text and responsive grid above it. Reuse CameraCard without duplicating status-color logic.

- [ ] **Step 3: Write Live View base tests**

Assert:

- connected: Đang trực tiếp.
- connecting: progress indicator with stable layout.
- offline: Mất kết nối, latest snapshot time and Thử lại.
- bottom navigation is absent.
- unknown camera shows not-found state.

- [ ] **Step 4: Implement Live View frame**

Build AppBar, active alert strip, AspectRatio 16/9 SnapshotFallback, connection status and a reserved action region. Decision Cards are added in Task 11.

- [ ] **Step 5: Run camera tests and commit**

Run:

~~~powershell
flutter test test/features/cameras/presentation
flutter analyze
git add lib/features/cameras/presentation test/features/cameras/presentation
git commit -m "feat: build camera list and live view states"
~~~

### Task 11: Implement Decision Cards, emergency sheet and dialer adapter

**Ownership:** Event interaction agent. Must use emil-design-eng and apple-design.

**Files:**
- Create: lib/features/events/presentation/widgets/decision_cards.dart
- Create: lib/features/events/presentation/widgets/emergency_contact_sheet.dart
- Create: lib/features/events/application/emergency_contact_launcher.dart
- Modify: lib/features/cameras/presentation/live_view_screen.dart
- Modify: test/features/cameras/presentation/live_view_screen_test.dart

- [ ] **Step 1: Add a launcher abstraction and fake**

Interface:

~~~dart
abstract interface class EmergencyContactLauncher {
  Future<bool> openDialer(String phoneNumber);
}
~~~

Production implementation uses Uri(scheme: 'tel', path: phoneNumber), canLaunchUrl and launchUrl. Tests override the provider with a fake that records the last number and call count.

- [ ] **Step 2: Write Decision Card and sheet tests**

Assert:

- all three cards are full-width and at least 48dp high.
- tapping Cần trợ giúp only opens the sheet.
- dismissing the sheet makes no repository call.
- after dismissing the sheet without selecting a contact, all three Decision Cards are still visible and Cần trợ giúp can open the sheet again.
- selecting user_minh first commits needsHelp + contactSelected, then opens the dialer.
- selecting 115 uses the identical path with contactTarget 115.
- a second contact while needsHelp does not append markedNeedsHelp.
- returning from dialer shows Đã liên hệ được / Chưa liên hệ được.
- Chưa liên hệ được keeps needsHelp.
- direct safe shows snackbar Đã đóng cảnh báo — Hoàn tác for 3.5 seconds.
- undo calls undoDirectConfirmedSafe.
- needsHelp resolution shows no Undo.
- falseAlarm writes falseAlarm status and leaves a history-visible event.

- [ ] **Step 3: Implement DecisionCards**

Use three vertical InkWell/Card surfaces:

1. Cần trợ giúp: red hierarchy, full card tap.
2. Người thân an toàn: green hierarchy.
3. Đây là báo giả: gray hierarchy.

Press feedback uses scale 0.98 for 100-140ms. Reduced motion removes scale and retains color/opacity feedback.

- [ ] **Step 4: Implement emergency sheet**

The sheet lists callable members except current user and a Gọi 115 row. Rows share one callback signature:

~~~dart
Future<void> onContactSelected(String targetId, String phoneNumber)
~~~

Close button simply pops. Focus starts at the sheet heading. Use 200-250ms non-bouncy sheet motion.

- [ ] **Step 5: Wire mutations and post-dialer outcome**

For pending, call markNeedsHelpAndSelectContact before opening dialer. For needsHelp, call recordContactSelected. If openDialer returns true, call recordDialerOpened. On app resume, show the outcome prompt and record the selected outcome. Launcher failure keeps needsHelp and shows a retryable snackbar.

- [ ] **Step 6: Run interaction tests and commit**

Run:

~~~powershell
flutter test test/features/cameras/presentation/live_view_screen_test.dart
flutter analyze
git add lib/features/events lib/features/cameras/presentation/live_view_screen.dart test/features/cameras/presentation/live_view_screen_test.dart
git commit -m "feat: add alert classification and emergency contact flow"
~~~

### Task 12: Implement Event History and Event Detail

**Ownership:** Event screens agent. Must use emil-design-eng.

**Files:**
- Replace: lib/features/events/presentation/event_history_screen.dart
- Replace: lib/features/events/presentation/event_detail_screen.dart
- Create: lib/features/events/presentation/widgets/event_list_item.dart
- Create: test/features/events/presentation/event_history_screen_test.dart
- Create: test/features/events/presentation/event_detail_screen_test.dart

- [x] **Step 1: Write History tests**

Assert filter chips, zone/time filtering, all four status labels, pending amber badge, needsHelp red badge, resolved empty state and false-alarm-rate formula.

Test zero resolved events displays Chưa đủ dữ liệu.

- [x] **Step 2: Implement Event History**

Use eventHistoryFilterProvider and eventHistoryProvider. EventListItem shows SnapshotFallback, zone, relative + absolute time, status badge and latest audit summary. Do not mutate source events inside the screen.

- [x] **Step 3: Write Detail tests**

Assert:

- pending uses amber badge.
- needsHelp uses red badge.
- confidence is formatted as percent but below zone/time hierarchy.
- audit trail shows actor, contact target and contact outcome.
- Xem lại camera routes to the camera ID.
- missing event renders a not-found state.

- [x] **Step 4: Implement Event Detail**

Reuse StatusBadge with reviewContext true. Format Vietnamese dates using intl. Render actions in chronological order with specific Vietnamese labels; do not expose enum names.

- [x] **Step 5: Run event screen tests and commit**

Run:

~~~powershell
flutter test test/features/events/presentation
flutter analyze
git add lib/features/events/presentation test/features/events/presentation
git commit -m "feat: build event history and detail screens"
~~~


### Task 13: Implement Link Household and Settings

**Ownership:** Household/settings agent.

**Files:**
- Replace: lib/features/household/presentation/link_household_screen.dart
- Replace: lib/features/settings/presentation/settings_screen.dart
- Create: test/features/household/presentation/link_household_screen_test.dart
- Create: test/features/settings/presentation/settings_screen_test.dart

- [x] **Step 1: Write Link Household tests**

Assert phone validation, loading button, invalid-phone inline error, successful mock link, QR alternative semantics and keyboard-safe scroll layout.

Use Vietnamese phone acceptance rule: 10 digits after removing spaces, starts with 0.

- [x] **Step 2: Implement Link Household**

Use Form + TextFormField with phone keyboard, FilledButton Nhận mã xác thực and outlined Quét mã QR. Mock link routes to /home after success. Do not implement a scanner or real OTP network flow.

- [x] **Step 3: Write Settings tests**

Assert member names/roles, invite action, zone switches, Telegram guidance, logout confirmation and unlink redirect. Verify 48dp targets at text scale 2.0.

- [x] **Step 4: Implement Settings**

Render three sections with Warm Guardian surfaces. Notification switches call HouseholdRepository.updateZonePreference. Telegram button shows mock guidance. Logout uses a confirmation dialog because it ends the linked session.

- [x] **Step 5: Run household/settings tests and commit**

Run:

~~~powershell
flutter test test/features/household test/features/settings
flutter analyze
git add lib/features/household lib/features/settings test/features/household test/features/settings
git commit -m "feat: build household linking and settings"
~~~


### Task 14: Finish navigation, integration tests, accessibility and report

**Ownership:** Root/integration agent. No feature agent edits files during this task.

**Files:**
- Modify: lib/app/router/app_router.dart
- Modify: lib/app/app.dart
- Create: integration_test/alert_flow_test.dart
- Create: test/goldens/warm_guardian_golden_test.dart
- Create: test/goldens/home_pending_320x568.png
- Create: test/goldens/home_needs_help_390x844.png
- Create: test/goldens/home_tablet_800x1280.png
- Create: BAO_CAO_UI.md
- Modify tests as required only to correct integration wiring

- [x] **Step 1: Replace every temporary route stub**

Verify app_router.dart points to final Home, Camera List, Live View, Event History, Event Detail, Settings and Link Household screens. Remove route-stub classes/files.

- [x] **Step 2: Write end-to-end direct-safe flow**

integration_test/alert_flow_test.dart must:

1. launch with linked mock household. linked = true is the intentional demo default; Link Household is exercised separately by link_household_screen_test.dart.
2. find pending Home banner.
3. tap Kiểm tra ngay.
4. verify Live View and Decision Cards.
5. tap Người thân an toàn.
6. verify snackbar and Home banner disappearance.
7. tap Hoàn tác within the window.
8. verify pending banner returns.

- [x] **Step 3: Add emergency-flow integration path**

In the same test file:

1. open pending event.
2. tap Cần trợ giúp.
3. select Minh Hoàng.
4. verify fake launcher receives the member phone number.
5. report Chưa liên hệ được.
6. verify needsHelp remains active.
7. reopen sheet and select 115.
8. verify fake launcher receives 115.
9. report Đã liên hệ được.
10. tap Đã hỗ trợ xong — người thân an toàn.
11. verify no Undo snackbar and History shows confirmedSafe.

> [!NOTE]
> **QA Note for Task 14:** Test audit trail hiện tại xác nhận từng dòng nội dung tồn tại nhưng chưa xác nhận thứ tự hiển thị đúng theo thời gian (chronological order). Bổ sung assertion kiểm tra vị trí/thứ tự hiển thị tương đối của các phần tử audit trail (ví dụ: dùng `tester.getTopLeft` hoặc danh sách thứ tự phần tử) trước khi hoàn thành dự án.


- [x] **Step 4: Add real golden regressions and run the responsive matrix**

Create test/goldens/warm_guardian_golden_test.dart using matchesGoldenFile. Fix TargetPlatform.android, devicePixelRatio 1.0, disable debug shadows and pump the Home screen with deterministic clocks/data. Capture:

~~~dart
await expectLater(
  find.byType(HomeScreen),
  matchesGoldenFile('home_pending_320x568.png'),
);
~~~

Repeat with exact files home_needs_help_390x844.png and home_tablet_800x1280.png. Generate and review baselines with:

~~~powershell
flutter test --update-goldens test/goldens/warm_guardian_golden_test.dart
flutter test test/goldens/warm_guardian_golden_test.dart
~~~

Expected: three PNG baselines are committed and the second command passes without regenerating them. These goldens cover visual regression; widget tests remain responsible for semantics and behavior.

Then run widget tests at:

Run widget tests at:

~~~text
320x568, textScale 1.0
390x844, textScale 1.3
800x1280, textScale 2.0
~~~

Check no overflow, all emergency actions have semantic labels, and no status relies on color alone.

- [x] **Step 5: Run full verification**

Run:

~~~powershell
dart format --output=none --set-exit-if-changed lib test integration_test
flutter analyze
flutter test
flutter test integration_test
~~~

Expected: formatter clean, analyzer clean, all unit/widget/integration tests pass.

- [x] **Step 6: Write BAO_CAO_UI.md in Vietnamese**

Include exactly:

1. Tóm tắt completed/missing work.
2. Danh sách files created/modified.
3. Packages added.
4. Commands: flutter pub get, flutter run, flutter test.
5. Assumptions from the approved design spec.
6. Next work: Dio/FastAPI, WebSocket, FCM, MJPEG and backend audit persistence.

- [x] **Step 7: Final app smoke run**

Run:

~~~powershell
flutter devices
flutter run
~~~

Expected: app opens without console errors on one available mobile emulator/device. Manually verify Home pending and needsHelp states, offline Cầu thang summary, emergency sheet and History colors.

- [x] **Step 8: Commit final integration**

Run:

~~~powershell
git add lib test integration_test BAO_CAO_UI.md pubspec.yaml pubspec.lock
git commit -m "feat: complete fall detection Flutter UI"
~~~

- [x] **Step 9: Request code review before publishing**

Use superpowers:requesting-code-review. Resolve correctness findings, rerun the full verification commands and create follow-up commits rather than amending existing commits.

## Plan completion criteria

- All seven screens are implemented and navigable.
- Home has distinct pending/needsHelp banners and names offline zones.
- Repository status changes and audit actions are atomic.
- markedNeedsHelp is written once.
- Direct-safe Undo is limited to the pending path.
- Emergency contacts and 115 share the same selection/dialer flow.
- History/Detail pending badges are amber; Home active pending banner is red.
- Warm Guardian tokens and WCAG contrast tests pass.
- flutter analyze, flutter test and integration tests pass.
- BAO_CAO_UI.md is complete in Vietnamese.
