import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/cameras/data/mock_camera_repository.dart';
import 'package:fall_detection_app/features/events/data/mock_event_repository.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/presentation/event_history_screen.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

String? _lastNavigatedPath;

Widget _buildHistoryApp({ProviderContainer? container}) {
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
    initialLocation: '/history',
    routes: [
      GoRoute(
        path: '/history',
        builder: (context, state) => const EventHistoryScreen(),
      ),
      GoRoute(
        path: '/events/:id',
        builder: (context, state) {
          final id = state.pathParameters['id']!;
          _lastNavigatedPath = '/events/$id';
          return Scaffold(body: Text('Event Detail $id'));
        },
      ),
    ],
  );

  return UncontrolledProviderScope(
    container: cont,
    child: MaterialApp.router(routerConfig: router),
  );
}

void main() {
  setUp(() {
    _lastNavigatedPath = null;
  });

  group('EventHistoryScreen', () {
    testWidgets('displays UTC event time as Asia/Saigon local time', (
      tester,
    ) async {
      expect(
        DateTime.utc(2026, 8, 2, 7, 30).toLocal().timeZoneOffset,
        const Duration(hours: 7),
        reason: 'This regression test must run in the Asia/Saigon timezone.',
      );
      final container = ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(MockCameraRepository()),
          eventRepositoryProvider.overrideWithValue(FakeUtcEventRepository()),
          householdRepositoryProvider.overrideWithValue(
            MockHouseholdRepository(),
          ),
        ],
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(_buildHistoryApp(container: container));
      await tester.pumpAndSettle();

      expect(find.text('14:30 - 02/08/2026'), findsOneWidget);
      expect(find.text('07:30 - 02/08/2026'), findsNothing);
    });

    testWidgets('renders without overflow at 320dp and text scale 2.0', (
      tester,
    ) async {
      tester.view.physicalSize = const Size(320, 800);
      tester.view.devicePixelRatio = 1;
      tester.platformDispatcher.textScaleFactorTestValue = 2.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);

      await tester.pumpWidget(_buildHistoryApp());
      await tester.pumpAndSettle();

      expect(find.text('Lịch sử sự kiện'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('renders filter tabs: Tất cả, Cần hỗ trợ, An toàn, Báo giả', (
      tester,
    ) async {
      await tester.pumpWidget(_buildHistoryApp());
      await tester.pumpAndSettle();

      expect(find.widgetWithText(ChoiceChip, 'Tất cả'), findsOneWidget);
      expect(find.widgetWithText(ChoiceChip, 'Cần hỗ trợ'), findsOneWidget);
      expect(find.widgetWithText(ChoiceChip, 'An toàn'), findsOneWidget);
      expect(find.widgetWithText(ChoiceChip, 'Báo giả'), findsOneWidget);
    });

    testWidgets('switching tab filters event list by status', (tester) async {
      await tester.pumpWidget(_buildHistoryApp());
      await tester.pumpAndSettle();

      // Tap 'Cần hỗ trợ' tab
      await tester.tap(find.widgetWithText(ChoiceChip, 'Cần hỗ trợ'));
      await tester.pumpAndSettle();

      // Should show Cầu thang (evt_003) which is needsHelp
      expect(find.text('Cầu thang'), findsOneWidget);
      expect(find.text('Phòng tắm'), findsNothing);

      // Tap 'An toàn' tab
      await tester.tap(find.widgetWithText(ChoiceChip, 'An toàn'));
      await tester.pumpAndSettle();

      // Should show confirmedSafe events
      expect(find.text('Hành lang'), findsWidgets);

      // Tap 'Báo giả' tab
      await tester.tap(find.widgetWithText(ChoiceChip, 'Báo giả'));
      await tester.pumpAndSettle();

      // Should show evt_005 (Phòng tắm - falseAlarm)
      expect(find.text('Phòng tắm'), findsWidgets);
    });

    testWidgets('search input filters events by zoneName', (tester) async {
      await tester.pumpWidget(_buildHistoryApp());
      await tester.pumpAndSettle();

      // Enter 'Phòng ngủ' in search bar
      final searchInput = find.byType(TextField);
      expect(searchInput, findsOneWidget);

      await tester.enterText(searchInput, 'Phòng ngủ');
      await tester.pumpAndSettle();

      expect(find.text('Phòng ngủ'), findsWidgets);
      expect(find.text('Cầu thang'), findsNothing);
    });

    testWidgets('tapping event item navigates to /events/:id', (tester) async {
      await tester.pumpWidget(_buildHistoryApp());
      await tester.pumpAndSettle();

      await tester.tap(find.text('Phòng tắm').first);
      await tester.pumpAndSettle();

      expect(_lastNavigatedPath, '/events/evt_001');
    });

    testWidgets(
      'displays Chưa đủ dữ liệu for false-alarm rate when zero resolved events exist',
      (tester) async {
        final mockRepo = FakeZeroResolvedEventsRepository();
        final container = ProviderContainer(
          overrides: [
            cameraRepositoryProvider.overrideWithValue(MockCameraRepository()),
            eventRepositoryProvider.overrideWithValue(mockRepo),
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
          ],
        );

        await tester.pumpWidget(_buildHistoryApp(container: container));
        await tester.pumpAndSettle();

        expect(find.text('Tỷ lệ báo giả: Chưa đủ dữ liệu'), findsOneWidget);
      },
    );
  });
}

class FakeZeroResolvedEventsRepository extends MockEventRepository {
  @override
  Stream<List<FallEvent>> watchEvents() async* {
    yield [
      FallEvent(
        eventId: 'evt_pending_only',
        cameraId: 'cam_01',
        zoneName: 'Phòng ngủ',
        timestamp: DateTime.now(),
        confidence: 0.9,
        verified: true,
        snapshotAssetPath: 'assets/mock/bedroom.png',
        status: FallEventStatus.pending,
      ),
    ];
  }
}

class FakeUtcEventRepository extends MockEventRepository {
  @override
  Stream<List<FallEvent>> watchEvents() async* {
    yield [
      FallEvent(
        eventId: 'evt_utc',
        cameraId: 'cam_01',
        zoneName: 'Phòng ngủ',
        timestamp: DateTime.utc(2026, 8, 2, 7, 30),
        confidence: 0.9,
        verified: true,
        snapshotAssetPath: 'assets/mock/bedroom.png',
        status: FallEventStatus.pending,
      ),
    ];
  }
}
