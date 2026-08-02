import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/domain/fall_event_action.dart';

abstract interface class EventRepository {
  Stream<List<FallEvent>> watchEvents();

  Stream<List<FallEventAction>> watchActions(String eventId);

  Future<FallEvent?> getEventById(String eventId);

  Future<FallEvent> confirmSafeFromPending(String eventId, String actorId);

  Future<FallEvent> markNeedsHelpAndSelectContact(
    String eventId,
    String actorId,
    String target,
  );

  Future<void> recordContactSelected(
    String eventId,
    String actorId,
    String target,
  );

  Future<void> recordDialerOpened(
    String eventId,
    String actorId,
    String target,
  );

  Future<void> recordContactOutcome(
    String eventId,
    String actorId,
    String target,
    ContactOutcome outcome,
  );

  Future<FallEvent> markFalseAlarm(String eventId, String actorId);

  Future<FallEvent> confirmSafeAfterHelp(String eventId, String actorId);

  Future<FallEvent> undoDirectConfirmedSafe(String eventId, String actorId);
}
