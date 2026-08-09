import 'dart:async';

import 'package:fall_detection_app/app/app.dart';
import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/cameras/data/mock_camera_repository.dart';
import 'package:fall_detection_app/features/cameras/presentation/live_view_screen.dart';
import 'package:fall_detection_app/features/events/data/event_repository.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/domain/fall_event_action.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/active_alert_banner.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:url_launcher_platform_interface/url_launcher_platform_interface.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  group('Alert Flow End-to-End Integration Tests', () {
    late FakeUrlLauncher fakeLauncher;

    setUp(() {
      fakeLauncher = FakeUrlLauncher();
      UrlLauncherPlatform.instance = fakeLauncher;
    });

    testWidgets('Direct-safe flow with Undo restoration', (tester) async {
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final eventRepo = IntegrationMockEventRepository();
      final container = ProviderContainer(
        overrides: [
          cameraRepositoryProvider.overrideWithValue(MockCameraRepository()),
          eventRepositoryProvider.overrideWithValue(eventRepo),
          householdRepositoryProvider.overrideWithValue(
            MockHouseholdRepository(),
          ),
        ],
      );
      addTearDown(container.dispose);

      // 1. Launch with linked mock household (linked = true default)
      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: const FallDetectionApp(),
        ),
      );
      await tester.pumpAndSettle();

      // 2. Find pending Home banner
      expect(find.byType(ActiveAlertBanner), findsOneWidget);
      expect(find.textContaining('Phát hiện té ngã'), findsOneWidget);

      // 3. Tap ActiveAlertBanner to open Live View
      await tester.tap(find.byType(ActiveAlertBanner));
      await tester.pumpAndSettle();

      // 4. Verify Live View and Decision Cards
      expect(find.byType(LiveViewScreen), findsOneWidget);
      expect(find.text('Người thân an toàn'), findsOneWidget);
      expect(find.text('Cần trợ giúp'), findsOneWidget);

      // 5. Tap "Người thân an toàn"
      await tester.tap(find.text('Người thân an toàn'));
      await tester.pumpAndSettle();

      // 6. Verify snackbar and Home banner disappearance
      expect(find.text('Đã xác nhận người thân an toàn'), findsOneWidget);
      expect(find.byType(ActiveAlertBanner), findsNothing);

      // 7. Tap "Hoàn tác" within the window
      final undoButton = find.text('Hoàn tác');
      expect(undoButton, findsOneWidget);
      await tester.tap(undoButton);
      await tester.pumpAndSettle();

      // 8. Verify pending banner returns
      expect(find.byType(ActiveAlertBanner), findsOneWidget);
      expect(find.textContaining('Phát hiện té ngã'), findsOneWidget);
    });

    testWidgets(
      'Emergency flow: contact attempts, emergency 115, and confirmed safe resolution',
      (tester) async {
        tester.view.physicalSize = const Size(390, 844);
        tester.view.devicePixelRatio = 1.0;
        addTearDown(tester.view.resetPhysicalSize);

        final eventRepo = IntegrationMockEventRepository();
        final container = ProviderContainer(
          overrides: [
            cameraRepositoryProvider.overrideWithValue(MockCameraRepository()),
            eventRepositoryProvider.overrideWithValue(eventRepo),
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
          ],
        );
        addTearDown(container.dispose);

        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: container,
            child: const FallDetectionApp(),
          ),
        );
        await tester.pumpAndSettle();

        // 1. Open pending event Live View
        await tester.tap(find.byType(ActiveAlertBanner));
        await tester.pumpAndSettle();

        // 2. Tap "Cần trợ giúp"
        await tester.tap(find.text('Cần trợ giúp'));
        await tester.pumpAndSettle();

        // Verify sheet opens with emergency targets
        expect(find.text('Danh sách liên hệ khẩn cấp'), findsOneWidget);

        // 3. Select Nguyễn Minh Anh
        final memberOption = find.textContaining('Nguyễn Minh Anh');
        expect(memberOption, findsOneWidget);
        await tester.tap(memberOption);
        await tester.pumpAndSettle();

        // 4. Verify fake launcher receives member phone number and status mutates atomically to needsHelp
        expect(fakeLauncher.launchedUrl, equals('tel:+84912345678'));
        final immediateEvent = await eventRepo.getEventById('evt_001');
        expect(immediateEvent?.status, equals(FallEventStatus.needsHelp));

        // 5. Report "Chưa liên hệ được" in outcome dialog
        final notReachedButton = find.text('Chưa liên hệ được');
        expect(notReachedButton, findsOneWidget);
        await tester.tap(notReachedButton);
        await tester.pumpAndSettle();

        // 6. Verify needsHelp remains active and card updates
        final activeEvent = await eventRepo.getEventById('evt_001');
        expect(activeEvent?.status, equals(FallEventStatus.needsHelp));
        expect(find.text('Đang xử lý khẩn cấp'), findsOneWidget);

        // 7. Reopen sheet via "Gọi lại cho người thân / 115"
        await tester.tap(find.text('Gọi lại cho người thân / 115'));
        await tester.pumpAndSettle();

        // 8. Select 115
        final e115Option = find.textContaining('Gọi cấp cứu 115');
        expect(e115Option, findsOneWidget);
        await tester.tap(e115Option);
        await tester.pumpAndSettle();

        // 9. Verify fake launcher receives 115
        expect(fakeLauncher.launchedUrl, equals('tel:115'));

        // 10. Report "Đã liên hệ được" in outcome dialog
        final reachedButton = find.text('Đã liên hệ được');
        expect(reachedButton, findsOneWidget);
        await tester.tap(reachedButton);
        await tester.pumpAndSettle();

        // 11. Tap "Đã hỗ trợ xong — người thân an toàn"
        final completeHelpButton = find.text(
          'Đã hỗ trợ xong — người thân an toàn',
        );
        expect(completeHelpButton, findsOneWidget);
        await tester.tap(completeHelpButton);
        await tester.pumpAndSettle();

        // 10. Verify no Undo snackbar and nav to History shows confirmedSafe
        expect(find.text('Hoàn tác'), findsNothing);

        // Pop back from LiveViewScreen shell route to Shell
        await tester.tap(find.byType(BackButton));
        await tester.pumpAndSettle();

        // Navigate to History tab via NavigationBar
        await tester.tap(
          find.descendant(
            of: find.byType(NavigationBar),
            matching: find.text('Lịch sử'),
          ),
        );
        await tester.pumpAndSettle();

        expect(find.text('Đã xác nhận an toàn'), findsWidgets);
      },
    );
  });
}

class IntegrationMockEventRepository implements EventRepository {
  FallEvent _event = FallEvent(
    eventId: 'evt_001',
    cameraId: 'cam_02',
    zoneName: 'Phòng tắm',
    timestamp: DateTime.now().subtract(const Duration(minutes: 2)),
    confidence: 0.94,
    verified: true,
    snapshotAssetPath: 'assets/mock/bathroom.png',
    status: FallEventStatus.pending,
  );

  final Map<String, List<FallEventAction>> _actions = {};
  final Map<String, FallEventStatus> _directSafePreviousStatus = {};

  final StreamController<List<FallEvent>> _eventsController =
      StreamController<List<FallEvent>>.broadcast();

  int _actionCounter = 1;

  String _nextActionId() {
    return 'action_${_actionCounter++}';
  }

  void _replaceEvent(FallEvent updated) {
    _event = updated;
    _eventsController.add(List.unmodifiable([_event]));
  }

  void _appendAction(FallEventAction action) {
    final list = _actions.putIfAbsent(action.eventId, () => []);
    list.add(action);
  }

  @override
  Stream<List<FallEvent>> watchEvents() async* {
    yield [_event];
    yield* _eventsController.stream;
  }

  @override
  Stream<List<FallEventAction>> watchActions(String eventId) async* {
    yield List.unmodifiable(_actions[eventId] ?? []);
  }

  @override
  Future<FallEvent?> getEventById(String eventId) async {
    if (eventId == 'evt_001') return _event;
    return null;
  }

  @override
  Future<FallEvent> confirmSafeFromPending(
    String eventId,
    String actorId,
  ) async {
    _directSafePreviousStatus[eventId] = _event.status;
    final updated = _event.copyWith(status: FallEventStatus.confirmedSafe);
    _replaceEvent(updated);
    _appendAction(
      FallEventAction(
        actionId: _nextActionId(),
        eventId: eventId,
        type: FallEventActionType.confirmedSafe,
        actorId: actorId,
        timestamp: DateTime.now(),
      ),
    );
    return updated;
  }

  @override
  Future<FallEvent> markNeedsHelpAndSelectContact(
    String eventId,
    String actorId,
    String target,
  ) async {
    final isFirst = _event.status == FallEventStatus.pending;
    final updated = _event.copyWith(status: FallEventStatus.needsHelp);
    _replaceEvent(updated);
    if (isFirst) {
      _appendAction(
        FallEventAction(
          actionId: _nextActionId(),
          eventId: eventId,
          type: FallEventActionType.markedNeedsHelp,
          actorId: actorId,
          timestamp: DateTime.now(),
        ),
      );
    }
    _appendAction(
      FallEventAction(
        actionId: _nextActionId(),
        eventId: eventId,
        type: FallEventActionType.contactSelected,
        actorId: actorId,
        timestamp: DateTime.now(),
        contactTarget: target,
      ),
    );
    return updated;
  }

  @override
  Future<void> recordContactSelected(
    String eventId,
    String actorId,
    String target,
  ) async {
    _appendAction(
      FallEventAction(
        actionId: _nextActionId(),
        eventId: eventId,
        type: FallEventActionType.contactSelected,
        actorId: actorId,
        timestamp: DateTime.now(),
        contactTarget: target,
      ),
    );
  }

  @override
  Future<void> recordDialerOpened(
    String eventId,
    String actorId,
    String target,
  ) async {
    _appendAction(
      FallEventAction(
        actionId: _nextActionId(),
        eventId: eventId,
        type: FallEventActionType.dialerOpened,
        actorId: actorId,
        timestamp: DateTime.now(),
        contactTarget: target,
      ),
    );
  }

  @override
  Future<void> recordContactOutcome(
    String eventId,
    String actorId,
    String target,
    ContactOutcome outcome,
  ) async {
    _appendAction(
      FallEventAction(
        actionId: _nextActionId(),
        eventId: eventId,
        type: FallEventActionType.contactOutcomeRecorded,
        actorId: actorId,
        timestamp: DateTime.now(),
        contactTarget: target,
        contactOutcome: outcome,
      ),
    );
  }

  @override
  Future<FallEvent> markFalseAlarm(String eventId, String actorId) async {
    final updated = _event.copyWith(status: FallEventStatus.falseAlarm);
    _replaceEvent(updated);
    return updated;
  }

  @override
  Future<FallEvent> confirmSafeAfterHelp(String eventId, String actorId) async {
    final updated = _event.copyWith(status: FallEventStatus.confirmedSafe);
    _replaceEvent(updated);
    _appendAction(
      FallEventAction(
        actionId: _nextActionId(),
        eventId: eventId,
        type: FallEventActionType.confirmedSafe,
        actorId: actorId,
        timestamp: DateTime.now(),
      ),
    );
    return updated;
  }

  @override
  Future<FallEvent> undoDirectConfirmedSafe(
    String eventId,
    String actorId,
  ) async {
    final updated = _event.copyWith(status: FallEventStatus.pending);
    _replaceEvent(updated);
    return updated;
  }
}

class FakeUrlLauncher extends UrlLauncherPlatform {
  String? launchedUrl;

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);

  @override
  Future<bool> canLaunch(String url) async => true;

  @override
  Future<bool> launchUrl(String url, LaunchOptions options) async {
    launchedUrl = url;
    return true;
  }
}
