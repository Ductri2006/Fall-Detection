import 'dart:async';

import 'package:fall_detection_app/features/events/data/mock_event_repository.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/domain/fall_event_action.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test(
    'watchActions sorts by timestamp and preserves repository sequence for ties',
    () async {
      final earlier = DateTime.utc(2026, 8, 2, 9, 1);
      final later = DateTime.utc(2026, 8, 2, 9, 2);
      final repository = MockEventRepository(
        seededActions: {
          'evt_003': [
            FallEventAction(
              actionId: 'late',
              eventId: 'evt_003',
              type: FallEventActionType.dialerOpened,
              actorId: 'user_current',
              timestamp: later,
              contactTarget: 'user_minh',
            ),
            FallEventAction(
              actionId: 'first-at-tie',
              eventId: 'evt_003',
              type: FallEventActionType.markedNeedsHelp,
              actorId: 'user_current',
              timestamp: earlier,
            ),
            FallEventAction(
              actionId: 'second-at-tie',
              eventId: 'evt_003',
              type: FallEventActionType.contactSelected,
              actorId: 'user_current',
              timestamp: earlier,
              contactTarget: 'user_minh',
            ),
          ],
        },
      );

      final actions = await repository.watchActions('evt_003').first;

      expect(actions.map((action) => action.actionId), [
        'first-at-tie',
        'second-at-tie',
        'late',
      ]);
    },
  );

  test(
    'watchActions snapshots are immutable and detached from later writes',
    () async {
      final repository = MockEventRepository();
      final initial = await repository.watchActions('evt_001').first;

      expect(() => initial.clear(), throwsUnsupportedError);

      await repository.markNeedsHelpAndSelectContact(
        'evt_001',
        'user_current',
        'user_minh',
      );

      expect(initial, isEmpty);
      expect(await repository.watchActions('evt_001').first, hasLength(2));
    },
  );

  test(
    'watchActions does not lose a mutation triggered by its initial callback',
    () async {
      final repository = MockEventRepository();
      final snapshots = <List<FallEventAction>>[];
      final updateReceived = Completer<void>();

      final subscription = repository.watchActions('evt_001').listen((actions) {
        snapshots.add(actions);
        if (snapshots.length == 1) {
          unawaited(
            repository.markNeedsHelpAndSelectContact(
              'evt_001',
              'user_current',
              'user_minh',
            ),
          );
        } else if (!updateReceived.isCompleted) {
          updateReceived.complete();
        }
      });

      await updateReceived.future.timeout(const Duration(seconds: 1));

      expect(snapshots, hasLength(2));
      expect(snapshots.first, isEmpty);
      expect(snapshots.last.map((action) => action.type), [
        FallEventActionType.markedNeedsHelp,
        FallEventActionType.contactSelected,
      ]);

      await subscription.cancel();
    },
  );

  test(
    'first contact selection writes status and both actions atomically',
    () async {
      final repository = MockEventRepository();
      final event = await repository.markNeedsHelpAndSelectContact(
        'evt_001',
        'user_current',
        'user_minh',
      );
      final actions = await repository.watchActions('evt_001').first;

      expect(event.status, FallEventStatus.needsHelp);
      expect(
        actions.map((action) => action.type),
        containsAll([
          FallEventActionType.markedNeedsHelp,
          FallEventActionType.contactSelected,
        ]),
      );
    },
  );

  test(
    'first contact emits one complete action batch before the event update',
    () async {
      final repository = MockEventRepository();
      final emissionOrder = <String>[];
      final actionUpdates = <List<FallEventAction>>[];
      final eventUpdates = <List<FallEvent>>[];
      final initialActions = Completer<void>();
      final initialEvents = Completer<void>();
      final updatesComplete = Completer<void>();

      void completeWhenReady() {
        if (actionUpdates.isNotEmpty &&
            eventUpdates.isNotEmpty &&
            !updatesComplete.isCompleted) {
          updatesComplete.complete();
        }
      }

      var actionEmissionCount = 0;
      final actionSubscription = repository.watchActions('evt_001').listen((
        actions,
      ) {
        if (actionEmissionCount++ == 0) {
          initialActions.complete();
          return;
        }
        emissionOrder.add('actions');
        actionUpdates.add(actions);
        completeWhenReady();
      });

      var eventEmissionCount = 0;
      final eventSubscription = repository.watchEvents().listen((events) {
        if (eventEmissionCount++ == 0) {
          initialEvents.complete();
          return;
        }
        emissionOrder.add('events');
        eventUpdates.add(events);
        completeWhenReady();
      });

      await Future.wait([initialActions.future, initialEvents.future]);
      await repository.markNeedsHelpAndSelectContact(
        'evt_001',
        'user_current',
        'user_minh',
      );
      await updatesComplete.future.timeout(const Duration(seconds: 1));
      await Future<void>.delayed(Duration.zero);

      expect(emissionOrder, ['actions', 'events']);
      expect(actionUpdates, hasLength(1));
      expect(actionUpdates.single.map((action) => action.type), [
        FallEventActionType.markedNeedsHelp,
        FallEventActionType.contactSelected,
      ]);
      expect(eventUpdates, hasLength(1));
      expect(
        eventUpdates.single
            .singleWhere((event) => event.eventId == 'evt_001')
            .status,
        FallEventStatus.needsHelp,
      );

      await actionSubscription.cancel();
      await eventSubscription.cancel();
    },
  );

  test('later contact selection does not repeat markedNeedsHelp', () async {
    final repository = MockEventRepository();
    await repository.markNeedsHelpAndSelectContact(
      'evt_001',
      'user_current',
      'user_minh',
    );
    await repository.recordContactSelected('evt_001', 'user_current', '115');
    final actions = await repository.watchActions('evt_001').first;

    expect(
      actions.where(
        (action) => action.type == FallEventActionType.markedNeedsHelp,
      ),
      hasLength(1),
    );
    expect(
      actions.where(
        (action) => action.type == FallEventActionType.contactSelected,
      ),
      hasLength(2),
    );
  });

  test('not reached outcome keeps needsHelp', () async {
    final repository = MockEventRepository();
    await repository.markNeedsHelpAndSelectContact(
      'evt_001',
      'user_current',
      'user_minh',
    );
    await repository.recordContactOutcome(
      'evt_001',
      'user_current',
      'user_minh',
      ContactOutcome.notReached,
    );

    expect(
      (await repository.getEventById('evt_001'))!.status,
      FallEventStatus.needsHelp,
    );
  });

  test('contact audit APIs reject events outside needsHelp', () async {
    final repository = MockEventRepository();

    await expectLater(
      repository.recordContactSelected('evt_001', 'user_current', '115'),
      throwsStateError,
    );
    await expectLater(
      repository.recordDialerOpened('evt_004', 'user_current', 'user_minh'),
      throwsStateError,
    );
    await expectLater(
      repository.recordContactOutcome(
        'evt_005',
        'user_current',
        'user_minh',
        ContactOutcome.reached,
      ),
      throwsStateError,
    );
  });

  test('dialer requires an active selection for the same target', () async {
    final repository = MockEventRepository();
    await repository.markNeedsHelpAndSelectContact(
      'evt_001',
      'user_current',
      'user_minh',
    );

    await expectLater(
      repository.recordDialerOpened('evt_001', 'user_current', '115'),
      throwsStateError,
    );
  });

  test(
    'chronologically later dialer rejects duplicate despite insertion order',
    () async {
      final repository = MockEventRepository(
        seededActions: {
          'evt_003': [
            FallEventAction(
              actionId: 'dialer-written-first',
              eventId: 'evt_003',
              type: FallEventActionType.dialerOpened,
              actorId: 'user_current',
              timestamp: DateTime.utc(2026, 8, 2, 9, 2),
              contactTarget: 'user_minh',
            ),
            FallEventAction(
              actionId: 'selection-written-second',
              eventId: 'evt_003',
              type: FallEventActionType.contactSelected,
              actorId: 'user_current',
              timestamp: DateTime.utc(2026, 8, 2, 9, 1),
              contactTarget: 'user_minh',
            ),
          ],
        },
      );

      await expectLater(
        repository.recordDialerOpened('evt_003', 'user_current', 'user_minh'),
        throwsStateError,
      );
    },
  );

  test(
    'contact outcome allows a selected attempt without dialerOpened',
    () async {
      final repository = MockEventRepository();
      await repository.markNeedsHelpAndSelectContact(
        'evt_001',
        'user_current',
        'user_minh',
      );

      await repository.recordContactOutcome(
        'evt_001',
        'user_current',
        'user_minh',
        ContactOutcome.notReached,
      );

      final actions = await repository.watchActions('evt_001').first;
      expect(actions.last.type, FallEventActionType.contactOutcomeRecorded);
    },
  );

  test('contact outcome requires an active selection for the target', () async {
    final repository = MockEventRepository();
    await repository.markNeedsHelpAndSelectContact(
      'evt_001',
      'user_current',
      'user_minh',
    );

    await expectLater(
      repository.recordContactOutcome(
        'evt_001',
        'user_current',
        '115',
        ContactOutcome.reached,
      ),
      throwsStateError,
    );
  });

  test(
    'chronologically later outcome closes attempt despite insertion order',
    () async {
      final repository = MockEventRepository(
        seededActions: {
          'evt_003': [
            FallEventAction(
              actionId: 'outcome-written-first',
              eventId: 'evt_003',
              type: FallEventActionType.contactOutcomeRecorded,
              actorId: 'user_current',
              timestamp: DateTime.utc(2026, 8, 2, 9, 2),
              contactTarget: 'user_minh',
              contactOutcome: ContactOutcome.reached,
            ),
            FallEventAction(
              actionId: 'selection-written-second',
              eventId: 'evt_003',
              type: FallEventActionType.contactSelected,
              actorId: 'user_current',
              timestamp: DateTime.utc(2026, 8, 2, 9, 1),
              contactTarget: 'user_minh',
            ),
          ],
        },
      );

      await expectLater(
        repository.recordContactOutcome(
          'evt_003',
          'user_current',
          'user_minh',
          ContactOutcome.reached,
        ),
        throwsStateError,
      );
    },
  );

  test('duplicate and completed contact actions are rejected', () async {
    final repository = MockEventRepository();
    await repository.markNeedsHelpAndSelectContact(
      'evt_001',
      'user_current',
      'user_minh',
    );

    await expectLater(
      repository.recordContactSelected('evt_001', 'user_current', 'user_minh'),
      throwsStateError,
    );

    await repository.recordDialerOpened('evt_001', 'user_current', 'user_minh');
    await expectLater(
      repository.recordDialerOpened('evt_001', 'user_current', 'user_minh'),
      throwsStateError,
    );

    await repository.recordContactOutcome(
      'evt_001',
      'user_current',
      'user_minh',
      ContactOutcome.reached,
    );
    await expectLater(
      repository.recordContactOutcome(
        'evt_001',
        'user_current',
        'user_minh',
        ContactOutcome.reached,
      ),
      throwsStateError,
    );

    await repository.recordContactSelected(
      'evt_001',
      'user_current',
      'user_minh',
    );
  });

  test('undo is rejected after needsHelp resolution', () async {
    final repository = MockEventRepository();
    await repository.markNeedsHelpAndSelectContact(
      'evt_001',
      'user_current',
      '115',
    );
    await repository.confirmSafeAfterHelp('evt_001', 'user_current');

    await expectLater(
      repository.undoDirectConfirmedSafe('evt_001', 'user_current'),
      throwsStateError,
    );
  });

  test('direct safe from pending records action and allows undo', () async {
    final repository = MockEventRepository();
    final event = await repository.confirmSafeFromPending(
      'evt_001',
      'user_current',
    );

    expect(event.status, FallEventStatus.confirmedSafe);

    final actions = await repository.watchActions('evt_001').first;
    expect(actions.last.type, FallEventActionType.confirmedSafe);

    final restored = await repository.undoDirectConfirmedSafe(
      'evt_001',
      'user_current',
    );
    expect(restored.status, FallEventStatus.pending);

    final updatedActions = await repository.watchActions('evt_001').first;
    expect(
      updatedActions.last.type,
      FallEventActionType.undidDirectConfirmedSafe,
    );
  });

  test(
    'mark false alarm updates status and records falseAlarm action',
    () async {
      final repository = MockEventRepository();
      final event = await repository.markFalseAlarm('evt_001', 'user_current');

      expect(event.status, FallEventStatus.falseAlarm);

      final actions = await repository.watchActions('evt_001').first;
      expect(actions.last.type, FallEventActionType.falseAlarm);
    },
  );
}
