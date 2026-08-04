import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/domain/fall_event_action.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

final eventControllerProvider = NotifierProvider<EventController, Set<String>>(
  EventController.new,
);

class EventController extends Notifier<Set<String>> {
  @override
  Set<String> build() => const {};

  Future<T> _runAction<T>(String eventId, Future<T> Function() action) async {
    state = {...state, eventId};
    try {
      return await action();
    } finally {
      state = Set<String>.from(state)..remove(eventId);
    }
  }

  Future<FallEvent> confirmSafeFromPending(String eventId, String actorId) {
    return _runAction(
      eventId,
      () => ref
          .read(eventRepositoryProvider)
          .confirmSafeFromPending(eventId, actorId),
    );
  }

  Future<FallEvent> markNeedsHelpAndSelectContact(
    String eventId,
    String actorId,
    String target,
  ) {
    return _runAction(
      eventId,
      () => ref
          .read(eventRepositoryProvider)
          .markNeedsHelpAndSelectContact(eventId, actorId, target),
    );
  }

  Future<FallEvent> markFalseAlarm(String eventId, String actorId) {
    return _runAction(
      eventId,
      () => ref.read(eventRepositoryProvider).markFalseAlarm(eventId, actorId),
    );
  }

  Future<FallEvent> confirmSafeAfterHelp(String eventId, String actorId) {
    return _runAction(
      eventId,
      () => ref
          .read(eventRepositoryProvider)
          .confirmSafeAfterHelp(eventId, actorId),
    );
  }

  Future<void> recordContactSelected(
    String eventId,
    String actorId,
    String target,
  ) {
    return _runAction(
      eventId,
      () => ref
          .read(eventRepositoryProvider)
          .recordContactSelected(eventId, actorId, target),
    );
  }

  Future<void> recordDialerOpened(
    String eventId,
    String actorId,
    String target,
  ) {
    return _runAction(
      eventId,
      () => ref
          .read(eventRepositoryProvider)
          .recordDialerOpened(eventId, actorId, target),
    );
  }

  Future<void> recordContactOutcome(
    String eventId,
    String actorId,
    String target,
    ContactOutcome outcome,
  ) {
    return _runAction(
      eventId,
      () => ref
          .read(eventRepositoryProvider)
          .recordContactOutcome(eventId, actorId, target, outcome),
    );
  }

  Future<FallEvent> undoDirectConfirmedSafe(String eventId, String actorId) {
    return _runAction(
      eventId,
      () => ref
          .read(eventRepositoryProvider)
          .undoDirectConfirmedSafe(eventId, actorId),
    );
  }
}
