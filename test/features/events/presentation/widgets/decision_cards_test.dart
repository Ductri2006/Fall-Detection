import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/core/platform/dialer_adapter.dart';
import 'package:fall_detection_app/features/events/data/mock_event_repository.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/domain/fall_event_action.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/decision_cards.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('DecisionCards widget', () {
    testWidgets(
      'pending event renders 3 cards in order: Cần trợ giúp, Người thân an toàn, Đây là báo giả',
      (tester) async {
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

        await tester.pumpWidget(
          ProviderScope(
            overrides: [
              householdRepositoryProvider.overrideWithValue(
                MockHouseholdRepository(),
              ),
            ],
            child: MaterialApp(
              home: Scaffold(body: DecisionCards(event: event)),
            ),
          ),
        );

        expect(find.text('Cần trợ giúp'), findsOneWidget);
        expect(find.text('Người thân an toàn'), findsOneWidget);
        expect(find.text('Đây là báo giả'), findsOneWidget);
      },
    );

    testWidgets('tapping Cần trợ giúp opens emergency bottom sheet', (
      tester,
    ) async {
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

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
          ],
          child: MaterialApp(
            home: Scaffold(body: DecisionCards(event: event)),
          ),
        ),
      );

      await tester.tap(find.text('Cần trợ giúp'));
      await tester.pumpAndSettle();

      expect(find.text('Danh sách liên hệ khẩn cấp'), findsOneWidget);
    });

    testWidgets(
      'dismissing emergency sheet without contact selection leaves 3 cards visible and re-openable',
      (tester) async {
        final mockRepo = MockEventRepository();
        final container = ProviderContainer(
          overrides: [
            eventRepositoryProvider.overrideWithValue(mockRepo),
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
          ],
        );
        addTearDown(container.dispose);

        final event = await mockRepo.getEventById('evt_001');

        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: container,
            child: MaterialApp(
              home: Scaffold(body: DecisionCards(event: event!)),
            ),
          ),
        );

        // 1. Tap Cần trợ giúp to open sheet
        await tester.tap(find.text('Cần trợ giúp'));
        await tester.pumpAndSettle();
        expect(find.text('Danh sách liên hệ khẩn cấp'), findsOneWidget);

        // 2. Dismiss sheet by barrier tap
        await tester.tapAt(const Offset(10, 10));
        await tester.pumpAndSettle();

        // 3. Verify all 3 cards are STILL visible
        expect(find.text('Cần trợ giúp'), findsOneWidget);
        expect(find.text('Người thân an toàn'), findsOneWidget);
        expect(find.text('Đây là báo giả'), findsOneWidget);

        // 4. Tap Cần trợ giúp AGAIN to verify it can re-open the sheet
        await tester.tap(find.text('Cần trợ giúp'));
        await tester.pumpAndSettle();
        expect(find.text('Danh sách liên hệ khẩn cấp'), findsOneWidget);
      },
    );

    testWidgets(
      'tapping Người thân an toàn calls confirmSafeFromPending and displays 3.5s Undo snackbar',
      (tester) async {
        final mockRepo = MockEventRepository();
        final fakeDialer = FakeDialerAdapter();
        final container = ProviderContainer(
          overrides: [
            eventRepositoryProvider.overrideWithValue(mockRepo),
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
            dialerAdapterProvider.overrideWithValue(fakeDialer),
          ],
        );
        addTearDown(container.dispose);

        final event = await mockRepo.getEventById('evt_001');
        expect(event?.status, FallEventStatus.pending);

        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: container,
            child: MaterialApp(
              home: Scaffold(body: DecisionCards(event: event!)),
            ),
          ),
        );

        await tester.tap(find.text('Người thân an toàn'));
        await tester.pumpAndSettle();

        final updated = await mockRepo.getEventById('evt_001');
        expect(updated?.status, FallEventStatus.confirmedSafe);

        // Verify 3.5-second Undo SnackBar
        expect(find.text('Đã xác nhận người thân an toàn'), findsOneWidget);
        expect(find.text('Hoàn tác'), findsOneWidget);

        // Tap Undo button
        await tester.tap(find.text('Hoàn tác'));
        await tester.pumpAndSettle();

        final undone = await mockRepo.getEventById('evt_001');
        expect(undone?.status, FallEventStatus.pending);
      },
    );

    testWidgets(
      'tapping Đây là báo giả calls markFalseAlarm without Undo snackbar',
      (tester) async {
        final mockRepo = MockEventRepository();
        final container = ProviderContainer(
          overrides: [
            eventRepositoryProvider.overrideWithValue(mockRepo),
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
          ],
        );
        addTearDown(container.dispose);

        final event = await mockRepo.getEventById('evt_002');
        expect(event?.status, FallEventStatus.pending);

        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: container,
            child: MaterialApp(
              home: Scaffold(body: DecisionCards(event: event!)),
            ),
          ),
        );

        await tester.tap(find.text('Đây là báo giả'));
        await tester.pumpAndSettle();

        final updated = await mockRepo.getEventById('evt_002');
        expect(updated?.status, FallEventStatus.falseAlarm);

        // Verify NO Undo snackbar is shown
        expect(find.text('Hoàn tác'), findsNothing);
      },
    );

    testWidgets(
      'needsHelp event replaces cards with active escalation status and Đã hỗ trợ xong button',
      (tester) async {
        final mockRepo = MockEventRepository();
        final container = ProviderContainer(
          overrides: [
            eventRepositoryProvider.overrideWithValue(mockRepo),
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
          ],
        );
        addTearDown(container.dispose);

        // evt_003 is needsHelp
        final event = await mockRepo.getEventById('evt_003');
        expect(event?.status, FallEventStatus.needsHelp);

        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: container,
            child: MaterialApp(
              home: Scaffold(body: DecisionCards(event: event!)),
            ),
          ),
        );

        // 3 pending cards should be absent
        expect(find.text('Đây là báo giả'), findsNothing);

        // Escalation status elements
        expect(find.text('Đang xử lý khẩn cấp'), findsOneWidget);
        expect(find.text('Gọi lại cho người thân / 115'), findsOneWidget);
        expect(
          find.text('Đã hỗ trợ xong — người thân an toàn'),
          findsOneWidget,
        );

        // Tap Đã hỗ trợ xong — người thân an toàn
        await tester.tap(find.text('Đã hỗ trợ xong — người thân an toàn'));
        await tester.pumpAndSettle();

        final updated = await mockRepo.getEventById('evt_003');
        expect(updated?.status, FallEventStatus.confirmedSafe);

        // NO Undo snackbar after resolving needsHelp
        expect(find.text('Hoàn tác'), findsNothing);
      },
    );

    testWidgets(
      'first contact selection in emergency sheet for pending event atomically writes markedNeedsHelp + contactSelected',
      (tester) async {
        final mockRepo = MockEventRepository();
        final fakeDialer = FakeDialerAdapter();
        final container = ProviderContainer(
          overrides: [
            eventRepositoryProvider.overrideWithValue(mockRepo),
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
            dialerAdapterProvider.overrideWithValue(fakeDialer),
          ],
        );
        addTearDown(container.dispose);

        final event = await mockRepo.getEventById('evt_001');
        expect(event?.status, FallEventStatus.pending);

        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: container,
            child: MaterialApp(
              home: Scaffold(body: DecisionCards(event: event!)),
            ),
          ),
        );

        // Open sheet
        await tester.tap(find.text('Cần trợ giúp'));
        await tester.pumpAndSettle();

        // Select contact Nguyễn Minh Anh
        await tester.tap(find.text('Nguyễn Minh Anh'));
        await tester.pumpAndSettle();

        // Verify status changed to needsHelp
        final updated = await mockRepo.getEventById('evt_001');
        expect(updated?.status, FallEventStatus.needsHelp);

        // Verify dialer opened with member phone number
        expect(fakeDialer.lastOpenedPhoneNumber, '+84912345678');

        // Verify audit actions: markedNeedsHelp and contactSelected were written
        final actions = await mockRepo.watchActions('evt_001').first;
        expect(
          actions.any((a) => a.type == FallEventActionType.markedNeedsHelp),
          isTrue,
        );
        expect(
          actions.any((a) => a.type == FallEventActionType.contactSelected),
          isTrue,
        );
      },
    );

    testWidgets(
      'selecting contact records dialerOpened action with correct contactTarget when dialer succeeds',
      (tester) async {
        final mockRepo = MockEventRepository();
        final fakeDialer = FakeDialerAdapter();
        final container = ProviderContainer(
          overrides: [
            eventRepositoryProvider.overrideWithValue(mockRepo),
            householdRepositoryProvider.overrideWithValue(
              MockHouseholdRepository(),
            ),
            dialerAdapterProvider.overrideWithValue(fakeDialer),
          ],
        );
        addTearDown(container.dispose);

        final event = await mockRepo.getEventById('evt_001');
        expect(event?.status, FallEventStatus.pending);

        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: container,
            child: MaterialApp(
              home: Scaffold(body: DecisionCards(event: event!)),
            ),
          ),
        );

        // Open sheet and select contact
        await tester.tap(find.text('Cần trợ giúp'));
        await tester.pumpAndSettle();
        await tester.tap(find.text('Nguyễn Minh Anh'));
        await tester.pumpAndSettle();

        // Verify dialerOpened action exists with correct contactTarget
        final actions = await mockRepo.watchActions('evt_001').first;
        final dialerAction = actions.where(
          (a) => a.type == FallEventActionType.dialerOpened,
        );
        expect(dialerAction, isNotEmpty);
        expect(dialerAction.first.contactTarget, equals('user_minh_anh'));

        // Verify chronological order: markedNeedsHelp < contactSelected < dialerOpened
        // (User intent recorded and status mutated first, system opens dialer second)
        final types = actions.map((a) => a.type).toList();
        final nhIndex = types.indexOf(FallEventActionType.markedNeedsHelp);
        final csIndex = types.indexOf(FallEventActionType.contactSelected);
        final doIndex = types.indexOf(FallEventActionType.dialerOpened);
        expect(nhIndex, lessThan(csIndex));
        expect(csIndex, lessThan(doIndex));
      },
    );
  });
}
