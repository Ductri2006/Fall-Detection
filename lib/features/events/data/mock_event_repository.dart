import 'dart:async';

import 'package:fall_detection_app/features/events/data/event_repository.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/domain/fall_event_action.dart';

class MockEventRepository implements EventRepository {
  MockEventRepository() {
    _events = [
      FallEvent(
        eventId: 'evt_001',
        cameraId: 'cam_02',
        zoneName: 'Phòng tắm',
        timestamp: DateTime(2026, 8, 2, 14, 30),
        confidence: 0.92,
        verified: true,
        snapshotAssetPath: 'assets/mock/bathroom.png',
        status: FallEventStatus.pending,
      ),
      FallEvent(
        eventId: 'evt_002',
        cameraId: 'cam_01',
        zoneName: 'Phòng ngủ',
        timestamp: DateTime(2026, 8, 2, 11, 15),
        confidence: 0.88,
        verified: true,
        snapshotAssetPath: 'assets/mock/bedroom.png',
        status: FallEventStatus.pending,
      ),
      FallEvent(
        eventId: 'evt_003',
        cameraId: 'cam_03',
        zoneName: 'Cầu thang',
        timestamp: DateTime(2026, 8, 2, 9, 0),
        confidence: 0.95,
        verified: true,
        snapshotAssetPath: 'assets/mock/stairs.png',
        status: FallEventStatus.needsHelp,
      ),
      FallEvent(
        eventId: 'evt_004',
        cameraId: 'cam_04',
        zoneName: 'Phòng khách',
        timestamp: DateTime(2026, 8, 1, 18, 20),
        confidence: 0.85,
        verified: true,
        snapshotAssetPath: 'assets/mock/living.png',
        status: FallEventStatus.confirmedSafe,
      ),
      FallEvent(
        eventId: 'evt_005',
        cameraId: 'cam_02',
        zoneName: 'Phòng tắm',
        timestamp: DateTime(2026, 8, 1, 10, 5),
        confidence: 0.78,
        verified: false,
        snapshotAssetPath: 'assets/mock/bathroom.png',
        status: FallEventStatus.falseAlarm,
      ),
      FallEvent(
        eventId: 'evt_006',
        cameraId: 'cam_05',
        zoneName: 'Hành lang',
        timestamp: DateTime(2026, 7, 31, 16, 45),
        confidence: 0.91,
        verified: true,
        snapshotAssetPath: 'assets/mock/hall.png',
        status: FallEventStatus.confirmedSafe,
      ),
      FallEvent(
        eventId: 'evt_007',
        cameraId: 'cam_01',
        zoneName: 'Phòng ngủ',
        timestamp: DateTime(2026, 7, 31, 8, 30),
        confidence: 0.82,
        verified: false,
        snapshotAssetPath: 'assets/mock/bedroom.png',
        status: FallEventStatus.falseAlarm,
      ),
      FallEvent(
        eventId: 'evt_008',
        cameraId: 'cam_03',
        zoneName: 'Cầu thang',
        timestamp: DateTime(2026, 7, 30, 21, 10),
        confidence: 0.89,
        verified: true,
        snapshotAssetPath: 'assets/mock/stairs.png',
        status: FallEventStatus.confirmedSafe,
      ),
    ];

    _actions['evt_003'] = [
      FallEventAction(
        actionId: _nextActionId(),
        eventId: 'evt_003',
        type: FallEventActionType.markedNeedsHelp,
        actorId: 'user_current',
        timestamp: DateTime(2026, 8, 2, 9, 1),
      ),
      FallEventAction(
        actionId: _nextActionId(),
        eventId: 'evt_003',
        type: FallEventActionType.contactSelected,
        actorId: 'user_current',
        timestamp: DateTime(2026, 8, 2, 9, 1),
        contactTarget: 'user_minh',
      ),
    ];

    _actions['evt_004'] = [
      FallEventAction(
        actionId: _nextActionId(),
        eventId: 'evt_004',
        type: FallEventActionType.confirmedSafe,
        actorId: 'user_current',
        timestamp: DateTime(2026, 8, 1, 18, 22),
      ),
    ];

    _actions['evt_005'] = [
      FallEventAction(
        actionId: _nextActionId(),
        eventId: 'evt_005',
        type: FallEventActionType.falseAlarm,
        actorId: 'user_current',
        timestamp: DateTime(2026, 8, 1, 10, 7),
      ),
    ];
  }

  late final List<FallEvent> _events;
  final Map<String, List<FallEventAction>> _actions = {};
  final Map<String, FallEventStatus> _directSafePreviousStatus = {};

  final StreamController<List<FallEvent>> _eventsController =
      StreamController<List<FallEvent>>.broadcast();
  final Map<String, StreamController<List<FallEventAction>>>
  _actionControllers = {};

  int _actionCounter = 1;

  String _nextActionId() {
    final id = 'action_${_actionCounter.toString().padLeft(3, '0')}';
    _actionCounter++;
    return id;
  }

  FallEvent _requireEvent(String eventId) {
    for (final event in _events) {
      if (event.eventId == eventId) return event;
    }
    throw StateError('Event not found: $eventId');
  }

  void _replaceEvent(FallEvent updated) {
    final index = _events.indexWhere((e) => e.eventId == updated.eventId);
    if (index != -1) {
      _events[index] = updated;
      _eventsController.add(List.unmodifiable(_events));
    }
  }

  void _appendAction(FallEventAction action) {
    final list = _actions.putIfAbsent(action.eventId, () => []);
    list.add(action);
    if (_actionControllers.containsKey(action.eventId)) {
      _actionControllers[action.eventId]!.add(List.unmodifiable(list));
    }
  }

  StreamController<List<FallEventAction>> _getOrCreateActionController(
    String eventId,
  ) {
    return _actionControllers.putIfAbsent(
      eventId,
      () => StreamController<List<FallEventAction>>.broadcast(),
    );
  }

  @override
  Stream<List<FallEvent>> watchEvents() async* {
    yield List.unmodifiable(_events);
    yield* _eventsController.stream;
  }

  @override
  Stream<List<FallEventAction>> watchActions(String eventId) async* {
    final list = _actions[eventId] ?? const [];
    yield List.unmodifiable(list);
    yield* _getOrCreateActionController(eventId).stream;
  }

  @override
  Future<FallEvent?> getEventById(String eventId) async {
    for (final event in _events) {
      if (event.eventId == eventId) return event;
    }
    return null;
  }

  @override
  Future<FallEvent> confirmSafeFromPending(
    String eventId,
    String actorId,
  ) async {
    final event = _requireEvent(eventId);
    if (event.status != FallEventStatus.pending) {
      throw StateError(
        'Cannot confirm safe from pending for event in status ${event.status}',
      );
    }

    _directSafePreviousStatus[eventId] = event.status;
    final updated = event.copyWith(status: FallEventStatus.confirmedSafe);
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
    final event = _requireEvent(eventId);
    final isFirstNeedsHelp = event.status == FallEventStatus.pending;

    if (!isFirstNeedsHelp && event.status != FallEventStatus.needsHelp) {
      throw StateError(
        'Cannot transition to needsHelp from status ${event.status}',
      );
    }

    final updated = isFirstNeedsHelp
        ? event.copyWith(status: FallEventStatus.needsHelp)
        : event;
    if (isFirstNeedsHelp) {
      _replaceEvent(updated);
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
    _requireEvent(eventId);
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
    _requireEvent(eventId);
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
    _requireEvent(eventId);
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
    final event = _requireEvent(eventId);
    if (event.status != FallEventStatus.pending) {
      throw StateError(
        'Cannot mark false alarm for event in status ${event.status}',
      );
    }

    final updated = event.copyWith(status: FallEventStatus.falseAlarm);
    _replaceEvent(updated);
    _appendAction(
      FallEventAction(
        actionId: _nextActionId(),
        eventId: eventId,
        type: FallEventActionType.falseAlarm,
        actorId: actorId,
        timestamp: DateTime.now(),
      ),
    );
    return updated;
  }

  @override
  Future<FallEvent> confirmSafeAfterHelp(String eventId, String actorId) async {
    final event = _requireEvent(eventId);
    if (event.status != FallEventStatus.needsHelp) {
      throw StateError(
        'Cannot confirm safe after help for event in status ${event.status}',
      );
    }

    _directSafePreviousStatus.remove(eventId);
    final updated = event.copyWith(status: FallEventStatus.confirmedSafe);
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
    final previousStatus = _directSafePreviousStatus[eventId];
    if (previousStatus != FallEventStatus.pending) {
      throw StateError(
        'Undo is only allowed for direct pending to confirmedSafe transition',
      );
    }

    final event = _requireEvent(eventId);
    if (event.status != FallEventStatus.confirmedSafe) {
      throw StateError(
        'Cannot undo direct confirmed safe when event status is ${event.status}',
      );
    }

    _directSafePreviousStatus.remove(eventId);
    final updated = event.copyWith(status: FallEventStatus.pending);
    _replaceEvent(updated);
    _appendAction(
      FallEventAction(
        actionId: _nextActionId(),
        eventId: eventId,
        type: FallEventActionType.undidDirectConfirmedSafe,
        actorId: actorId,
        timestamp: DateTime.now(),
      ),
    );
    return updated;
  }
}
