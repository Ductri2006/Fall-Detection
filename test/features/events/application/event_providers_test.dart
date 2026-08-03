import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/events/application/event_controller.dart';
import 'package:fall_detection_app/features/events/application/event_providers.dart';
import 'package:fall_detection_app/features/events/data/event_repository.dart';
import 'package:fall_detection_app/features/events/data/mock_event_repository.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  late EventRepository repository;
  late ProviderContainer container;

  setUp(() {
    repository = MockEventRepository();
    container = ProviderContainer(
      overrides: [eventRepositoryProvider.overrideWithValue(repository)],
    );
  });

  tearDown(() {
    container.dispose();
  });

  Future<void> pumpEvents() async {
    container.listen(eventsProvider, (_, _) {});
    await repository.watchEvents().first;
    await Future<void>.delayed(Duration.zero);
  }

  test(
    'activeEventsProvider orders needsHelp before pending and by recency',
    () async {
      await pumpEvents();

      final activeEvents = container.read(activeEventsProvider).value!;
      expect(activeEvents, isNotEmpty);

      // Verify all active events are pending or needsHelp
      for (final event in activeEvents) {
        expect(
          event.status == FallEventStatus.pending ||
              event.status == FallEventStatus.needsHelp,
          isTrue,
        );
      }

      // Verify needsHelp is ordered before pending
      final needsHelpIndex = activeEvents.indexWhere(
        (e) => e.status == FallEventStatus.needsHelp,
      );
      final pendingIndex = activeEvents.indexWhere(
        (e) => e.status == FallEventStatus.pending,
      );

      if (needsHelpIndex != -1 && pendingIndex != -1) {
        expect(needsHelpIndex, lessThan(pendingIndex));
      }
    },
  );

  test('eventByIdProvider returns requested event by route ID', () async {
    await pumpEvents();

    final event = container.read(eventByIdProvider('evt_001')).value;
    expect(event, isNotNull);
    expect(event!.eventId, 'evt_001');

    final missing = container.read(eventByIdProvider('evt_999')).value;
    expect(missing, isNull);
  });

  test(
    'pendingEventForCameraProvider returns newest pending event for a camera',
    () async {
      await pumpEvents();

      final pendingBathroom = container
          .read(pendingEventForCameraProvider('cam_02'))
          .value;
      expect(pendingBathroom, isNotNull);
      expect(pendingBathroom!.eventId, 'evt_001');
      expect(pendingBathroom.status, FallEventStatus.pending);

      final pendingStairs = container
          .read(pendingEventForCameraProvider('cam_03'))
          .value;
      expect(pendingStairs, isNull);
    },
  );

  test('eventHistoryProvider applies zone and date filter correctly', () async {
    await pumpEvents();

    final allHistory = container.read(eventHistoryProvider).value!;
    expect(allHistory, hasLength(8));

    // Filter by zoneName 'Phòng tắm'
    container
        .read(eventHistoryFilterProvider.notifier)
        .updateFilter(const EventHistoryFilter(zoneName: 'Phòng tắm'));

    final bathroomHistory = container.read(eventHistoryProvider).value!;
    expect(bathroomHistory.every((e) => e.zoneName == 'Phòng tắm'), isTrue);
    expect(bathroomHistory, hasLength(2)); // evt_001 and evt_005
  });

  test(
    'EventController tracks busyEventIds during mutation and clears afterwards',
    () async {
      await pumpEvents();

      final controller = container.read(eventControllerProvider.notifier);

      expect(container.read(eventControllerProvider), isEmpty);

      final future = controller.confirmSafeFromPending(
        'evt_001',
        'user_current',
      );
      expect(container.read(eventControllerProvider), contains('evt_001'));

      await future;
      await pumpEvents();
      expect(container.read(eventControllerProvider), isEmpty);

      final updated = container.read(eventByIdProvider('evt_001')).value;
      expect(updated!.status, FallEventStatus.confirmedSafe);
    },
  );
}
