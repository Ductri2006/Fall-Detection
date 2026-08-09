import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/domain/fall_event_action.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

final eventsProvider = StreamProvider<List<FallEvent>>(
  (ref) => ref.watch(eventRepositoryProvider).watchEvents(),
);

final activeEventsProvider = Provider<AsyncValue<List<FallEvent>>>((ref) {
  return ref.watch(eventsProvider).whenData((events) {
    final active = events
        .where(
          (event) =>
              event.status == FallEventStatus.pending ||
              event.status == FallEventStatus.needsHelp,
        )
        .toList();
    active.sort((a, b) {
      if (a.status != b.status) {
        return a.status == FallEventStatus.needsHelp ? -1 : 1;
      }
      return b.timestamp.compareTo(a.timestamp);
    });
    return active;
  });
});

FallEvent? _findEventById(List<FallEvent> events, String id) {
  for (final event in events) {
    if (event.eventId == id) return event;
  }
  return null;
}

final eventByIdProvider = Provider.family<AsyncValue<FallEvent?>, String>((
  ref,
  id,
) {
  return ref
      .watch(eventsProvider)
      .whenData((events) => _findEventById(events, id));
});

final pendingEventForCameraProvider =
    Provider.family<AsyncValue<FallEvent?>, String>((ref, cameraId) {
      return ref.watch(eventsProvider).whenData((events) {
        final pending =
            events
                .where(
                  (event) =>
                      event.cameraId == cameraId &&
                      event.status == FallEventStatus.pending,
                )
                .toList()
              ..sort((a, b) => b.timestamp.compareTo(a.timestamp));
        return pending.isEmpty ? null : pending.first;
      });
    });

class EventHistoryFilter {
  const EventHistoryFilter({
    this.zoneName,
    this.startDate,
    this.endDate,
    this.status,
  });

  final String? zoneName;
  final DateTime? startDate;
  final DateTime? endDate;
  final FallEventStatus? status;

  EventHistoryFilter copyWith({
    String? zoneName,
    DateTime? startDate,
    DateTime? endDate,
    FallEventStatus? status,
  }) {
    return EventHistoryFilter(
      zoneName: zoneName ?? this.zoneName,
      startDate: startDate ?? this.startDate,
      endDate: endDate ?? this.endDate,
      status: status ?? this.status,
    );
  }
}

class EventHistoryFilterNotifier extends Notifier<EventHistoryFilter> {
  @override
  EventHistoryFilter build() => const EventHistoryFilter();

  void updateFilter(EventHistoryFilter filter) {
    state = filter;
  }
}

final eventHistoryFilterProvider =
    NotifierProvider<EventHistoryFilterNotifier, EventHistoryFilter>(
      EventHistoryFilterNotifier.new,
    );

final eventHistoryProvider = Provider<AsyncValue<List<FallEvent>>>((ref) {
  final filter = ref.watch(eventHistoryFilterProvider);
  return ref.watch(eventsProvider).whenData((events) {
    return events.where((event) {
      if (filter.zoneName != null && filter.zoneName != event.zoneName) {
        return false;
      }
      if (filter.status != null && filter.status != event.status) {
        return false;
      }
      if (filter.startDate != null &&
          event.timestamp.isBefore(filter.startDate!)) {
        return false;
      }
      if (filter.endDate != null && event.timestamp.isAfter(filter.endDate!)) {
        return false;
      }
      return true;
    }).toList();
  });
});

final eventActionsProvider =
    StreamProvider.family<List<FallEventAction>, String>((ref, eventId) {
      return ref.watch(eventRepositoryProvider).watchActions(eventId);
    });
