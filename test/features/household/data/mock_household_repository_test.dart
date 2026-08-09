import 'dart:async';

import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('MockHouseholdRepository', () {
    late MockHouseholdRepository repository;

    setUp(() {
      repository = MockHouseholdRepository();
    });

    tearDown(() async {
      await repository.dispose();
    });

    test(
      'starts linked and streams the current state to each subscriber',
      () async {
        expect(await repository.watchLinkedState().first, isTrue);
        expect(await repository.watchLinkedState().first, isTrue);
      },
    );

    test(
      'includes the current user and two callable family contacts',
      () async {
        final members = await repository.watchMembers().first;

        expect(
          members.where((member) => member.userId == 'user_current'),
          hasLength(1),
        );
        final callableContacts = members
            .where(
              (member) =>
                  member.userId != 'user_current' &&
                  member.canReceiveEmergencyCalls,
            )
            .toList();
        expect(callableContacts, hasLength(2));
        expect(
          callableContacts.every(
            (member) =>
                member.name.trim().isNotEmpty &&
                member.phoneNumber.startsWith('+84'),
          ),
          isTrue,
        );
        expect(() => members.clear(), throwsUnsupportedError);
      },
    );

    test('streams the current member snapshot to each subscriber', () async {
      final first = await repository.watchMembers().first;
      final second = await repository.watchMembers().first;

      expect(
        second.map((member) => member.userId),
        first.map((member) => member.userId),
      );
      expect(identical(first, second), isFalse);
    });

    test('updates preferences without mutating an earlier snapshot', () async {
      final iterator = StreamIterator(repository.watchMembers());
      addTearDown(iterator.cancel);
      expect(await iterator.moveNext(), isTrue);
      final before = iterator.current;
      final priorPreference = before
          .singleWhere((member) => member.userId == 'user_current')
          .zoneNotificationPrefs['zone_stairs'];

      await repository.updateZonePreference(
        'user_current',
        'zone_stairs',
        false,
      );

      expect(await iterator.moveNext(), isTrue);
      final after = iterator.current;
      expect(identical(before, after), isFalse);
      expect(
        before
            .singleWhere((member) => member.userId == 'user_current')
            .zoneNotificationPrefs['zone_stairs'],
        priorPreference,
      );
      expect(
        after
            .singleWhere((member) => member.userId == 'user_current')
            .zoneNotificationPrefs['zone_stairs'],
        isFalse,
      );
      expect(() => after.clear(), throwsUnsupportedError);
      expect(
        () =>
            after
                    .singleWhere((member) => member.userId == 'user_current')
                    .zoneNotificationPrefs['zone_stairs'] =
                true,
        throwsUnsupportedError,
      );
    });

    test('emits unlink and link state transitions', () async {
      final iterator = StreamIterator(repository.watchLinkedState());
      addTearDown(iterator.cancel);
      expect(await iterator.moveNext(), isTrue);
      expect(iterator.current, isTrue);

      await repository.unlink();
      expect(await iterator.moveNext(), isTrue);
      expect(iterator.current, isFalse);

      await repository.linkWithPhone('+84901234567');
      expect(await iterator.moveNext(), isTrue);
      expect(iterator.current, isTrue);
    });
  });
}
