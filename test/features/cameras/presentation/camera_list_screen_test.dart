import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/cameras/data/mock_camera_repository.dart';
import 'package:fall_detection_app/features/cameras/domain/camera.dart';
import 'package:fall_detection_app/features/cameras/presentation/camera_list_screen.dart';
import 'package:fall_detection_app/features/cameras/presentation/widgets/camera_card.dart';
import 'package:fall_detection_app/features/events/data/mock_event_repository.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

String? _lastNavigatedPath;

Widget _buildTestApp({ProviderContainer? container, double textScale = 1}) {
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

  final router = GoRouter(
    initialLocation: '/cameras',
    routes: [
      GoRoute(
        path: '/cameras',
        builder: (context, state) => const CameraListScreen(),
      ),
      GoRoute(
        path: '/cameras/:id/live',
        builder: (context, state) {
          final id = state.pathParameters['id']!;
          _lastNavigatedPath = '/cameras/$id/live';
          return Scaffold(body: Text('Live View $id'));
        },
      ),
    ],
  );

  return UncontrolledProviderScope(
    container: cont,
    child: MaterialApp.router(
      routerConfig: router,
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(
          context,
        ).copyWith(textScaler: TextScaler.linear(textScale)),
        child: child!,
      ),
    ),
  );
}

void main() {
  setUp(() {
    _lastNavigatedPath = null;
  });

  group('CameraListScreen', () {
    testWidgets('displays camera cards when data is loaded', (tester) async {
      await tester.pumpWidget(_buildTestApp());
      await tester.pumpAndSettle();

      expect(find.text('Danh sách camera'), findsOneWidget);
      expect(find.byType(CameraCard), findsWidgets);
      expect(find.text('Camera phòng ngủ'), findsOneWidget);
      expect(find.text('Camera cầu thang'), findsOneWidget);
    });

    testWidgets('shows restricted zone badge and explicit offline copy', (
      tester,
    ) async {
      await tester.pumpWidget(_buildTestApp());
      await tester.pumpAndSettle();

      // Restricted zone badge on cam_01 (Phòng ngủ)
      expect(find.text('Khu vực nguy hiểm'), findsWidgets);

      // Explicit offline copy on cam_03 (Cầu thang)
      expect(find.text('Mất kết nối'), findsOneWidget);
      expect(find.text('Kiểm tra nguồn điện'), findsOneWidget);
    });

    testWidgets('shows empty state when camera list is empty', (tester) async {
      final container = ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(
            FakeEmptyCameraRepository(),
          ),
        ],
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(_buildTestApp(container: container));
      await tester.pumpAndSettle();

      expect(find.text('Chưa có camera nào'), findsOneWidget);
      expect(find.textContaining('kỹ thuật'), findsOneWidget);
    });

    testWidgets('shows error state with retry button on repository error', (
      tester,
    ) async {
      final container = ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(
            FakeErrorCameraRepository(),
          ),
        ],
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(_buildTestApp(container: container));
      await tester.pumpAndSettle();

      expect(find.text('Không thể tải dữ liệu'), findsOneWidget);
      expect(find.text('Thử lại'), findsOneWidget);
    });

    testWidgets('shows loading state while cameras are loading', (
      tester,
    ) async {
      final container = ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(
            FakeLoadingCameraRepository(),
          ),
        ],
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(_buildTestApp(container: container));
      await tester.pump();

      expect(find.byType(CircularProgressIndicator), findsOneWidget);
    });

    testWidgets('tapping camera card navigates to Live View', (tester) async {
      await tester.pumpWidget(_buildTestApp());
      await tester.pumpAndSettle();

      await tester.tap(find.text('Camera phòng ngủ'));
      await tester.pumpAndSettle();

      expect(_lastNavigatedPath, '/cameras/cam_01/live');
    });

    testWidgets('supports 320dp and text scale 2.0 without overflow', (
      tester,
    ) async {
      tester.view.physicalSize = const Size(320, 800);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      await tester.pumpWidget(_buildTestApp(textScale: 2));
      await tester.pumpAndSettle();

      expect(find.byType(CameraCard), findsWidgets);
      expect(tester.takeException(), isNull);
    });
  });
}

class FakeEmptyCameraRepository extends MockCameraRepository {
  @override
  Stream<List<Camera>> watchCameras() async* {
    yield [];
  }
}

class FakeErrorCameraRepository extends MockCameraRepository {
  @override
  Stream<List<Camera>> watchCameras() async* {
    yield* Stream.error(Exception('Connection failure'));
  }
}

class FakeLoadingCameraRepository extends MockCameraRepository {
  @override
  Stream<List<Camera>> watchCameras() {
    // Return a stream that never emits so it stays in loading state
    return const Stream.empty();
  }
}
