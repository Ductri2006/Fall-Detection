import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/cameras/data/mock_camera_repository.dart';
import 'package:fall_detection_app/features/cameras/domain/camera.dart';
import 'package:fall_detection_app/features/cameras/presentation/widgets/camera_card.dart';
import 'package:fall_detection_app/features/events/data/mock_event_repository.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/active_alert_banner.dart';
import 'package:fall_detection_app/features/home/presentation/home_screen.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

/// Route path captured during navigation.
String? _lastNavigatedPath;

/// Builds [HomeScreen] inside a minimal GoRouter and ProviderScope.
Widget _buildTestApp() {
  final router = GoRouter(
    initialLocation: '/home',
    routes: [
      GoRoute(path: '/home', builder: (context, state) => const HomeScreen()),
      GoRoute(
        path: '/cameras',
        builder: (context, state) {
          _lastNavigatedPath = '/cameras';
          return const Scaffold(body: Text('Camera List'));
        },
      ),
      GoRoute(
        path: '/cameras/:id/live',
        builder: (context, state) {
          final cameraId = state.pathParameters['id']!;
          final eventId = state.uri.queryParameters['eventId'];
          _lastNavigatedPath =
              '/cameras/$cameraId/live${eventId != null ? '?eventId=$eventId' : ''}';
          return const Scaffold(body: Text('Live View'));
        },
      ),
    ],
  );

  return ProviderScope(
    overrides: [
      cameraRepositoryProvider.overrideWithValue(MockCameraRepository()),
      eventRepositoryProvider.overrideWithValue(MockEventRepository()),
      householdRepositoryProvider.overrideWithValue(MockHouseholdRepository()),
    ],
    child: MaterialApp.router(routerConfig: router),
  );
}

void main() {
  setUp(() {
    _lastNavigatedPath = null;
  });

  group('HomeScreen', () {
    testWidgets('renders ActiveAlertBanner when active events exist', (
      tester,
    ) async {
      await tester.pumpWidget(_buildTestApp());
      await tester.pumpAndSettle();

      expect(find.byType(ActiveAlertBanner), findsOneWidget);
    });

    testWidgets('needsHelp sorts above pending and shows Xử lý khẩn cấp', (
      tester,
    ) async {
      await tester.pumpWidget(_buildTestApp());
      await tester.pumpAndSettle();

      // The banner should show needsHelp event (evt_003, Cầu thang)
      // because activeEventsProvider sorts needsHelp above pending.
      expect(find.text('Đang cần hỗ trợ tại Cầu thang'), findsOneWidget);
      expect(find.text('Xử lý khẩn cấp'), findsOneWidget);
    });

    testWidgets('health summary says camera count and names offline cameras', (
      tester,
    ) async {
      await tester.pumpWidget(_buildTestApp());
      await tester.pumpAndSettle();

      // Mock data: 5 cameras, 4 online, 1 offline (cam_03, Cầu thang)
      expect(find.text('4/5 camera hoạt động'), findsOneWidget);
      expect(find.textContaining('1 camera mất kết nối'), findsOneWidget);
      expect(find.textContaining('Cầu thang'), findsWidgets);
    });

    testWidgets('offline camera card is explicit with Mất kết nối', (
      tester,
    ) async {
      await tester.pumpWidget(_buildTestApp());
      await tester.pumpAndSettle();

      // There should be CameraCard widgets rendered
      expect(find.byType(CameraCard), findsWidgets);

      // Scroll down to find the offline camera text
      await tester.scrollUntilVisible(
        find.text('Mất kết nối'),
        200,
        scrollable: find.byType(Scrollable).first,
      );
      expect(find.text('Mất kết nối'), findsWidgets);
    });

    testWidgets('narrow width (320) renders without overflow', (tester) async {
      tester.view.physicalSize = const Size(320, 800);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      await tester.pumpWidget(_buildTestApp());
      await tester.pumpAndSettle();

      // Should render without overflow exceptions.
      // Verify the home screen scaffold is present.
      expect(find.text('Warm Guardian'), findsOneWidget);
    });

    testWidgets(
      'tapping banner routes to Live View with cameraId and eventId',
      (tester) async {
        await tester.pumpWidget(_buildTestApp());
        await tester.pumpAndSettle();

        // Tap the ActiveAlertBanner (needsHelp evt_003, cam_03)
        await tester.tap(find.byType(ActiveAlertBanner));
        await tester.pumpAndSettle();

        expect(_lastNavigatedPath, '/cameras/cam_03/live?eventId=evt_003');
      },
    );

    testWidgets('tapping Xem tất cả routes to /cameras', (tester) async {
      await tester.pumpWidget(_buildTestApp());
      await tester.pumpAndSettle();

      final seeAllFinder = find.text('Xem tất cả');
      expect(seeAllFinder, findsOneWidget);

      await tester.tap(seeAllFinder);
      await tester.pumpAndSettle();

      expect(_lastNavigatedPath, '/cameras');
    });

    testWidgets(
      'health summary joins multiple offline camera zone names with commas',
      (tester) async {
        final mockRepo = FakeMultipleOfflineCameraRepository();
        final container = ProviderContainer(
          overrides: [
            cameraRepositoryProvider.overrideWithValue(mockRepo),
            eventRepositoryProvider.overrideWithValue(MockEventRepository()),
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
          ],
        );
        addTearDown(container.dispose);

        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: container,
            child: MaterialApp(home: const HomeScreen()),
          ),
        );
        await tester.pumpAndSettle();

        expect(find.text('3/5 camera hoạt động'), findsOneWidget);
        expect(
          find.text('2 camera mất kết nối — Phòng tắm, Cầu thang'),
          findsOneWidget,
        );
      },
    );

    testWidgets('offline state is data-driven for a non-stair zone', (
      tester,
    ) async {
      final container = ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(
            FakeLivingRoomOfflineCameraRepository(),
          ),
          eventRepositoryProvider.overrideWithValue(MockEventRepository()),
          householdRepositoryProvider.overrideWithValue(
            MockHouseholdRepository(),
          ),
        ],
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: const MaterialApp(home: HomeScreen()),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('0/1 camera hoạt động'), findsOneWidget);
      expect(find.text('1 camera mất kết nối — Phòng khách'), findsOneWidget);
      expect(find.text('Camera phòng khách'), findsOneWidget);
      expect(find.text('Mất kết nối'), findsOneWidget);
    });
  });
}

class FakeLivingRoomOfflineCameraRepository extends MockCameraRepository {
  @override
  Stream<List<Camera>> watchCameras() async* {
    yield [
      Camera(
        cameraId: 'cam_living_offline',
        name: 'Camera phòng khách',
        zoneId: 'zone_living',
        zoneName: 'Phòng khách',
        isRestrictedZone: false,
        status: CameraStatus.offline,
      ),
    ];
  }
}

class FakeMultipleOfflineCameraRepository extends MockCameraRepository {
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
      ),
      Camera(
        cameraId: 'cam_02',
        name: 'Camera phòng tắm',
        zoneId: 'zone_bathroom',
        zoneName: 'Phòng tắm',
        isRestrictedZone: true,
        status: CameraStatus.offline,
      ),
      Camera(
        cameraId: 'cam_03',
        name: 'Camera cầu thang',
        zoneId: 'zone_stairs',
        zoneName: 'Cầu thang',
        isRestrictedZone: true,
        status: CameraStatus.offline,
      ),
      Camera(
        cameraId: 'cam_04',
        name: 'Camera phòng khách',
        zoneId: 'zone_living',
        zoneName: 'Phòng khách',
        isRestrictedZone: false,
        status: CameraStatus.online,
      ),
      Camera(
        cameraId: 'cam_05',
        name: 'Camera hành lang',
        zoneId: 'zone_hall',
        zoneName: 'Hành lang',
        isRestrictedZone: false,
        status: CameraStatus.online,
      ),
    ];
  }
}
