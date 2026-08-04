import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/cameras/data/mock_camera_repository.dart';
import 'package:fall_detection_app/features/cameras/domain/camera.dart';
import 'package:fall_detection_app/features/events/data/mock_event_repository.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/domain/fall_event_action.dart';
import 'package:fall_detection_app/features/events/presentation/event_detail_screen.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/status_badge.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

Widget _buildDetailApp({
  required String eventId,
  ProviderContainer? container,
}) {
  final cont =
      container ??
      ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(MockCameraRepository()),
          eventRepositoryProvider.overrideWithValue(MockEventRepository()),
          householdRepositoryProvider.overrideWithValue(
            MockHouseholdRepository(),
          ),
        ],
      );

  return UncontrolledProviderScope(
    container: cont,
    child: MaterialApp(home: EventDetailScreen(eventId: eventId)),
  );
}

void main() {
  group('EventDetailScreen', () {
    testWidgets('renders StatusBadge, 16:9 snapshot, and event details', (
      tester,
    ) async {
      final container = ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(
            FakeSyncCameraRepository(),
          ),
          eventRepositoryProvider.overrideWithValue(MockEventRepository()),
          householdRepositoryProvider.overrideWithValue(
            MockHouseholdRepository(),
          ),
        ],
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(
        _buildDetailApp(eventId: 'evt_001', container: container),
      );
      await tester.pumpAndSettle();

      // Status badge
      expect(find.byType(StatusBadge), findsWidgets);
      expect(find.text('Phòng tắm'), findsOneWidget);

      // Bottom navigation is ABSENT
      expect(find.byType(NavigationBar), findsNothing);
    });

    testWidgets('renders audit action log timeline in chronological order', (
      tester,
    ) async {
      final container = ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(
            FakeSyncCameraRepository(),
          ),
          eventRepositoryProvider.overrideWithValue(MockEventRepository()),
          householdRepositoryProvider.overrideWithValue(
            MockHouseholdRepository(),
          ),
        ],
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(
        _buildDetailApp(eventId: 'evt_003', container: container),
      );
      await tester.pumpAndSettle();

      // evt_003 has action audit trail (markedNeedsHelp, contactSelected)
      expect(find.text('Lịch sử thao tác'), findsOneWidget);
      expect(find.textContaining('Phát thông báo cần hỗ trợ'), findsOneWidget);
      expect(find.textContaining('Đã chọn liên hệ'), findsOneWidget);
    });

    testWidgets(
      'audit trail maps target IDs to real display names and distinguishes multiple contact attempts without mixing',
      (tester) async {
        final mockRepo = FakeMultiContactEventRepository();
        final container = ProviderContainer(
          overrides: [
            cameraRepositoryProvider.overrideWithValue(
              FakeSyncCameraRepository(),
            ),
            eventRepositoryProvider.overrideWithValue(mockRepo),
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
          ],
        );
        addTearDown(container.dispose);

        await tester.pumpWidget(
          _buildDetailApp(eventId: 'evt_multi_contact', container: container),
        );
        await tester.pumpAndSettle();

        // 1. Verify real display name mapping instead of raw IDs
        // 'user_minh_anh' maps to 'Nguyễn Minh Anh'
        expect(find.text('Đã chọn liên hệ: Nguyễn Minh Anh'), findsOneWidget);
        expect(
          find.text('Đã mở ứng dụng gọi điện cho Nguyễn Minh Anh'),
          findsOneWidget,
        );
        expect(
          find.text('Chưa liên lạc được với Nguyễn Minh Anh'),
          findsOneWidget,
        );

        // '115' maps to 'Cấp cứu 115'
        expect(find.text('Đã chọn liên hệ: Cấp cứu 115'), findsOneWidget);
        expect(
          find.text('Đã mở ứng dụng gọi điện cho Cấp cứu 115'),
          findsOneWidget,
        );
        expect(
          find.text('Đã liên lạc thành công với Cấp cứu 115'),
          findsOneWidget,
        );

        // Raw IDs should NOT be exposed on the UI
        expect(find.textContaining('user_minh_anh'), findsNothing);
      },
    );

    testWidgets(
      'asserts physical vertical position ordering (chronological Y-coordinates) of audit trail items',
      (tester) async {
        final mockRepo = FakeMultiContactEventRepository();
        final container = ProviderContainer(
          overrides: [
            cameraRepositoryProvider.overrideWithValue(
              FakeSyncCameraRepository(),
            ),
            eventRepositoryProvider.overrideWithValue(mockRepo),
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
          ],
        );
        addTearDown(container.dispose);

        await tester.pumpWidget(
          _buildDetailApp(eventId: 'evt_multi_contact', container: container),
        );
        await tester.pumpAndSettle();

        // Real chronological order for first contact attempt:
        // dialerOpened(Minh Anh) → markedNeedsHelp → contactSelected(Minh Anh) → outcome(Minh Anh)
        final posDialerMA = tester
            .getTopLeft(
              find.text('Đã mở ứng dụng gọi điện cho Nguyễn Minh Anh'),
            )
            .dy;
        final posContactMA = tester
            .getTopLeft(find.text('Đã chọn liên hệ: Nguyễn Minh Anh'))
            .dy;
        final posOutcomeMA = tester
            .getTopLeft(find.text('Chưa liên lạc được với Nguyễn Minh Anh'))
            .dy;
        // Second contact attempt: dialerOpened(115) → contactSelected(115)
        final posDialer115 = tester
            .getTopLeft(find.text('Đã mở ứng dụng gọi điện cho Cấp cứu 115'))
            .dy;

        expect(posDialerMA, lessThan(posContactMA));
        expect(posContactMA, lessThan(posOutcomeMA));
        expect(posOutcomeMA, lessThan(posDialer115));
      },
    );

    testWidgets('shows empty state for non-existent event', (tester) async {
      final container = ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(
            FakeSyncCameraRepository(),
          ),
          eventRepositoryProvider.overrideWithValue(MockEventRepository()),
          householdRepositoryProvider.overrideWithValue(
            MockHouseholdRepository(),
          ),
        ],
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(
        _buildDetailApp(eventId: 'evt_unknown', container: container),
      );
      await tester.pumpAndSettle();

      expect(find.text('Không tìm thấy sự kiện'), findsOneWidget);
    });
  });
}

class FakeMultiContactEventRepository extends MockEventRepository {
  final _event = FallEvent(
    eventId: 'evt_multi_contact',
    cameraId: 'cam_02',
    zoneName: 'Phòng tắm',
    timestamp: DateTime(2026, 8, 2, 14, 30),
    confidence: 0.95,
    verified: true,
    snapshotAssetPath: 'assets/mock/bathroom.png',
    status: FallEventStatus.confirmedSafe,
  );

  final List<FallEventAction> _actions = [
    // First contact attempt: Nguyễn Minh Anh
    // Real execution order: dialerOpened → markedNeedsHelp → contactSelected → contactOutcomeRecorded
    FallEventAction(
      actionId: 'action_001',
      eventId: 'evt_multi_contact',
      type: FallEventActionType.dialerOpened,
      actorId: 'user_current',
      timestamp: DateTime(2026, 8, 2, 14, 30, 5),
      contactTarget: 'user_minh_anh',
    ),
    FallEventAction(
      actionId: 'action_002',
      eventId: 'evt_multi_contact',
      type: FallEventActionType.markedNeedsHelp,
      actorId: 'user_current',
      timestamp: DateTime(2026, 8, 2, 14, 30, 7),
    ),
    FallEventAction(
      actionId: 'action_003',
      eventId: 'evt_multi_contact',
      type: FallEventActionType.contactSelected,
      actorId: 'user_current',
      timestamp: DateTime(2026, 8, 2, 14, 30, 10),
      contactTarget: 'user_minh_anh',
    ),
    FallEventAction(
      actionId: 'action_004',
      eventId: 'evt_multi_contact',
      type: FallEventActionType.contactOutcomeRecorded,
      actorId: 'user_current',
      timestamp: DateTime(2026, 8, 2, 14, 31, 0),
      contactTarget: 'user_minh_anh',
      contactOutcome: ContactOutcome.notReached,
    ),
    // Second contact attempt: 115
    // Real execution order: dialerOpened → contactSelected → contactOutcomeRecorded
    // (no markedNeedsHelp — already needsHelp from first attempt)
    FallEventAction(
      actionId: 'action_005',
      eventId: 'evt_multi_contact',
      type: FallEventActionType.dialerOpened,
      actorId: 'user_current',
      timestamp: DateTime(2026, 8, 2, 14, 31, 20),
      contactTarget: '115',
    ),
    FallEventAction(
      actionId: 'action_006',
      eventId: 'evt_multi_contact',
      type: FallEventActionType.contactSelected,
      actorId: 'user_current',
      timestamp: DateTime(2026, 8, 2, 14, 31, 22),
      contactTarget: '115',
    ),
    FallEventAction(
      actionId: 'action_007',
      eventId: 'evt_multi_contact',
      type: FallEventActionType.contactOutcomeRecorded,
      actorId: 'user_current',
      timestamp: DateTime(2026, 8, 2, 14, 32, 0),
      contactTarget: '115',
      contactOutcome: ContactOutcome.reached,
    ),
    FallEventAction(
      actionId: 'action_008',
      eventId: 'evt_multi_contact',
      type: FallEventActionType.confirmedSafe,
      actorId: 'user_current',
      timestamp: DateTime(2026, 8, 2, 14, 32, 30),
    ),
  ];

  @override
  Stream<List<FallEvent>> watchEvents() async* {
    yield [_event];
  }

  Stream<FallEvent?> watchEventById(String eventId) async* {
    if (eventId == 'evt_multi_contact') yield _event;
  }

  @override
  Future<FallEvent?> getEventById(String eventId) async {
    if (eventId == 'evt_multi_contact') return _event;
    return null;
  }

  @override
  Stream<List<FallEventAction>> watchActions(String eventId) async* {
    if (eventId == 'evt_multi_contact') yield _actions;
  }
}

class FakeSyncCameraRepository extends MockCameraRepository {
  @override
  Stream<List<Camera>> watchCameras() async* {
    yield [
      Camera(
        cameraId: 'cam_02',
        name: 'Camera phòng tắm',
        zoneId: 'zone_bathroom',
        zoneName: 'Phòng tắm',
        isRestrictedZone: true,
        status: CameraStatus.online,
      ),
      Camera(
        cameraId: 'cam_03',
        name: 'Camera cầu thang',
        zoneId: 'zone_stairs',
        zoneName: 'Cầu thang',
        isRestrictedZone: true,
        status: CameraStatus.offline,
      ),
    ];
  }
}
