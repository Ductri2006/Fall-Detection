import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/cameras/data/mock_camera_repository.dart';
import 'package:fall_detection_app/features/events/data/mock_event_repository.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/home/presentation/home_screen.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

Widget _buildGoldenHome({
  required Size surfaceSize,
  required double textScale,
  required FallEventStatus status,
}) {
  final repo = GoldenMockEventRepository(status);
  final container = ProviderContainer(
    overrides: [
      cameraRepositoryProvider.overrideWithValue(MockCameraRepository()),
      eventRepositoryProvider.overrideWithValue(repo),
      householdRepositoryProvider.overrideWithValue(MockHouseholdRepository()),
    ],
  );

  return UncontrolledProviderScope(
    container: container,
    child: MaterialApp(
      debugShowCheckedModeBanner: false,
      home: MediaQuery(
        data: MediaQueryData(
          size: surfaceSize,
          devicePixelRatio: 1.0,
          textScaler: TextScaler.linear(textScale),
        ),
        child: const HomeScreen(),
      ),
    ),
  );
}

void main() {
  group('Warm Guardian Golden & Responsive Matrix Tests', () {
    testWidgets(
      'captures Golden baseline for Home pending state on 320x568 screen',
      (tester) async {
        debugDisableShadows = true;
        addTearDown(() => debugDisableShadows = false);

        tester.view.physicalSize = const Size(320, 568);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);

        await tester.pumpWidget(
          _buildGoldenHome(
            surfaceSize: const Size(320, 568),
            textScale: 1.0,
            status: FallEventStatus.pending,
          ),
        );
        await tester.pumpAndSettle();

        await expectLater(
          find.byType(HomeScreen),
          matchesGoldenFile('home_pending_320x568.png'),
        );
      },
    );

    testWidgets(
      'captures Golden baseline for Home needsHelp state on 390x844 screen',
      (tester) async {
        debugDisableShadows = true;
        addTearDown(() => debugDisableShadows = false);

        tester.view.physicalSize = const Size(390, 844);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);

        await tester.pumpWidget(
          _buildGoldenHome(
            surfaceSize: const Size(390, 844),
            textScale: 1.3,
            status: FallEventStatus.needsHelp,
          ),
        );
        await tester.pumpAndSettle();

        await expectLater(
          find.byType(HomeScreen),
          matchesGoldenFile('home_needs_help_390x844.png'),
        );
      },
    );

    testWidgets(
      'captures Golden baseline for Home tablet state on 800x1280 screen',
      (tester) async {
        debugDisableShadows = true;
        addTearDown(() => debugDisableShadows = false);

        tester.view.physicalSize = const Size(800, 1280);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);

        await tester.pumpWidget(
          _buildGoldenHome(
            surfaceSize: const Size(800, 1280),
            textScale: 2.0,
            status: FallEventStatus.pending,
          ),
        );
        await tester.pumpAndSettle();

        await expectLater(
          find.byType(HomeScreen),
          matchesGoldenFile('home_tablet_800x1280.png'),
        );
      },
    );
  });
}

class GoldenMockEventRepository extends MockEventRepository {
  GoldenMockEventRepository(this.status);

  final FallEventStatus status;

  @override
  Stream<List<FallEvent>> watchEvents() async* {
    yield [
      FallEvent(
        eventId: 'evt_golden',
        cameraId: 'cam_02',
        zoneName: 'Phòng tắm',
        timestamp: DateTime(2026, 8, 2, 14, 30),
        confidence: 0.95,
        verified: true,
        snapshotAssetPath: 'assets/mock/bathroom.png',
        status: status,
      ),
    ];
  }
}
