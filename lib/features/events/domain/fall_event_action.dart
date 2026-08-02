enum FallEventActionType {
  markedNeedsHelp,
  contactSelected,
  dialerOpened,
  contactOutcomeRecorded,
  confirmedSafe,
  falseAlarm,
  undidDirectConfirmedSafe,
}

enum ContactOutcome { reached, notReached }

class FallEventAction {
  const FallEventAction({
    required this.actionId,
    required this.eventId,
    required this.type,
    required this.actorId,
    required this.timestamp,
    this.contactTarget,
    this.contactOutcome,
  });

  final String actionId;
  final String eventId;
  final FallEventActionType type;
  final String actorId;
  final DateTime timestamp;
  final String? contactTarget;
  final ContactOutcome? contactOutcome;
}
