import 'package:fall_detection_app/features/events/data/mock_event_repository.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/domain/fall_event_action.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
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
