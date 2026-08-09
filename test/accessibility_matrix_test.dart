import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/core/theme/app_theme.dart';
import 'package:fall_detection_app/features/cameras/data/mock_camera_repository.dart';
import 'package:fall_detection_app/features/cameras/domain/camera.dart';
import 'package:fall_detection_app/features/cameras/presentation/camera_list_screen.dart';
import 'package:fall_detection_app/features/cameras/presentation/live_view_screen.dart';
import 'package:fall_detection_app/features/events/data/mock_event_repository.dart';
import 'package:fall_detection_app/features/events/presentation/event_detail_screen.dart';
import 'package:fall_detection_app/features/events/presentation/event_history_screen.dart';
import 'package:fall_detection_app/features/home/presentation/home_screen.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:fall_detection_app/features/household/presentation/link_household_screen.dart';
import 'package:fall_detection_app/features/settings/presentation/settings_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

typedef ScreenBuilder = Widget Function();

ProviderContainer _container() => ProviderContainer(
  overrides: [
    cameraRepositoryProvider.overrideWithValue(SynchronousCameraRepository()),
    eventRepositoryProvider.overrideWithValue(MockEventRepository()),
    householdRepositoryProvider.overrideWithValue(MockHouseholdRepository()),
  ],
);

Widget _app(ProviderContainer container, Widget screen) {
  return UncontrolledProviderScope(
    container: container,
    child: MaterialApp(
      theme: AppTheme.light(),
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(
          context,
        ).copyWith(textScaler: const TextScaler.linear(2)),
        child: child!,
      ),
      home: screen,
    ),
  );
}

class SynchronousCameraRepository extends MockCameraRepository {
  @override
  Stream<List<Camera>> watchCameras() async* {
    yield [
      Camera(
        cameraId: 'cam_01',
        name: 'Camera phòng ngủ',
        zoneId: 'zone_bedroom',
        zoneName: 'Phòng ngủ',
        isRestrictedZone: true,
        status: CameraStatus.online,
        lastSnapshotAt: DateTime.utc(2026, 8, 2, 14, 29),
      ),
      Camera(
        cameraId: 'cam_02',
        name: 'Camera phòng tắm',
        zoneId: 'zone_bathroom',
        zoneName: 'Phòng tắm',
        isRestrictedZone: true,
        status: CameraStatus.online,
        lastSnapshotAt: DateTime.utc(2026, 8, 2, 14, 30),
      ),
      Camera(
        cameraId: 'cam_03',
        name: 'Camera cầu thang',
        zoneId: 'zone_stairs',
        zoneName: 'Cầu thang',
        isRestrictedZone: true,
        status: CameraStatus.offline,
        lastSnapshotAt: DateTime.utc(2026, 8, 2, 14, 28),
      ),
    ];
  }
}

void main() {
  final screens = <String, ScreenBuilder>{
    'Home': () => const HomeScreen(),
    'Camera List': () => const CameraListScreen(),
    'Live View': () =>
        const LiveViewScreen(cameraId: 'cam_02', eventId: 'evt_001'),
    'Event History': () => const EventHistoryScreen(),
    'Event Detail': () => const EventDetailScreen(eventId: 'evt_003'),
    'Link Household': () => const LinkHouseholdScreen(),
    'Settings': () => const SettingsScreen(),
  };

  for (final entry in screens.entries) {
    testWidgets('${entry.key} supports 320dp at text scale 2.0', (
      tester,
    ) async {
      tester.view.physicalSize = const Size(320, 800);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final container = _container();
      addTearDown(container.dispose);

      await tester.pumpWidget(_app(container, entry.value()));
      await tester.pumpAndSettle();

      expect(tester.takeException(), isNull);
    });
  }
}
