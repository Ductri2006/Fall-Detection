import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/domain/fall_event_action.dart';

abstract interface class EventRepository {
  Stream<List<FallEvent>> watchEvents();

  /// Emits immutable action snapshots in chronological order (oldest first).
  ///
  /// Actions with equal timestamps retain the repository's write sequence.
  Stream<List<FallEventAction>> watchActions(String eventId);

  Future<FallEvent?> getEventById(String eventId);

  Future<FallEvent> confirmSafeFromPending(String eventId, String actorId);

  Future<FallEvent> markNeedsHelpAndSelectContact(
    String eventId,
    String actorId,
    String target,
  );

  /// Starts a contact attempt while the event is in [FallEventStatus.needsHelp].
  ///
  /// A target cannot be selected again until its active attempt has an outcome.
  Future<void> recordContactSelected(
    String eventId,
    String actorId,
    String target,
  );

  /// Records a dialer launch for an active selection on a needs-help event.
  ///
  /// The same attempt cannot record more than one successful dialer launch.
  Future<void> recordDialerOpened(
    String eventId,
    String actorId,
    String target,
  );

  /// Completes an active contact attempt on a needs-help event.
  ///
  /// A dialer action is optional because opening the platform dialer can fail.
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
