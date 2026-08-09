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
  FallEventAction({
    required this.actionId,
    required this.eventId,
    required this.type,
    required this.actorId,
    required DateTime timestamp,
    this.contactTarget,
    this.contactOutcome,
  }) : timestamp = timestamp.toUtc() {
    final hasContactTarget = contactTarget?.trim().isNotEmpty ?? false;

    switch (type) {
      case FallEventActionType.contactSelected:
      case FallEventActionType.dialerOpened:
        if (!hasContactTarget) {
          throw ArgumentError.value(
            contactTarget,
            'contactTarget',
            'A non-empty contact target is required for $type.',
          );
        }
        if (contactOutcome != null) {
          throw ArgumentError.value(
            contactOutcome,
            'contactOutcome',
            '$type cannot record a contact outcome.',
          );
        }
      case FallEventActionType.contactOutcomeRecorded:
        if (!hasContactTarget) {
          throw ArgumentError.value(
            contactTarget,
            'contactTarget',
            'A non-empty contact target is required for $type.',
          );
        }
        if (contactOutcome == null) {
          throw ArgumentError.notNull('contactOutcome');
        }
      case FallEventActionType.markedNeedsHelp:
      case FallEventActionType.confirmedSafe:
      case FallEventActionType.falseAlarm:
      case FallEventActionType.undidDirectConfirmedSafe:
        if (contactTarget != null || contactOutcome != null) {
          throw ArgumentError(
            '$type cannot include contactTarget or contactOutcome.',
          );
        }
    }
  }

  final String actionId;
  final String eventId;
  final FallEventActionType type;
  final String actorId;
  final DateTime timestamp;
  final String? contactTarget;
  final ContactOutcome? contactOutcome;
}
