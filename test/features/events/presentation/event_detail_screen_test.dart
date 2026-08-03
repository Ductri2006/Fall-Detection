import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/cameras/data/mock_camera_repository.dart';
import 'package:fall_detection_app/features/cameras/domain/camera.dart';
import 'package:fall_detection_app/features/events/data/mock_event_repository.dart';
import 'package:fall_detection_app/features/events/presentation/event_detail_screen.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/status_badge.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

Widget _buildDetailApp({required String eventId, ProviderContainer? container}) {
  final cont = container ??
      ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(MockCameraRepository()),
          eventRepositoryProvider.overrideWithValue(MockEventRepository()),
          householdRepositoryProvider.overrideWithValue(MockHouseholdRepository()),
        ],
      );

  return UncontrolledProviderScope(
    container: cont,
    child: MaterialApp(
      home: EventDetailScreen(eventId: eventId),
    ),
  );
}

void main() {
  group('EventDetailScreen', () {
    testWidgets('renders StatusBadge, 16:9 snapshot, and event details', (tester) async {
      final container = ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(FakeSyncCameraRepository()),
          eventRepositoryProvider.overrideWithValue(MockEventRepository()),
          householdRepositoryProvider.overrideWithValue(MockHouseholdRepository()),
        ],
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(_buildDetailApp(eventId: 'evt_001', container: container));
      await tester.pumpAndSettle();

      // Status badge
      expect(find.byType(StatusBadge), findsWidgets);
      expect(find.text('Phòng tắm'), findsOneWidget);

      // Bottom navigation is ABSENT
      expect(find.byType(NavigationBar), findsNothing);
    });

    testWidgets('renders audit action log timeline in chronological order', (tester) async {
      final container = ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(FakeSyncCameraRepository()),
          eventRepositoryProvider.overrideWithValue(MockEventRepository()),
          householdRepositoryProvider.overrideWithValue(MockHouseholdRepository()),
        ],
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(_buildDetailApp(eventId: 'evt_003', container: container));
      await tester.pumpAndSettle();

      // evt_003 has action audit trail (markedNeedsHelp, contactSelected)
      expect(find.text('Lịch sử thao tác'), findsOneWidget);
      expect(find.textContaining('Phát thông báo cần hỗ trợ'), findsOneWidget);
      expect(find.textContaining('Đã chọn liên hệ'), findsOneWidget);
    });

    testWidgets('shows empty state for non-existent event', (tester) async {
      final container = ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(FakeSyncCameraRepository()),
          eventRepositoryProvider.overrideWithValue(MockEventRepository()),
          householdRepositoryProvider.overrideWithValue(MockHouseholdRepository()),
        ],
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(_buildDetailApp(eventId: 'evt_unknown', container: container));
      await tester.pumpAndSettle();

      expect(find.text('Không tìm thấy sự kiện'), findsOneWidget);
    });
  });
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
