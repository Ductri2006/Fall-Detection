import 'dart:async';

import 'package:fall_detection_app/features/household/data/household_repository.dart';
import 'package:fall_detection_app/features/household/domain/household_member.dart';

class MockHouseholdRepository implements HouseholdRepository {
  MockHouseholdRepository()
    : _members = List.unmodifiable([
        HouseholdMember(
          userId: 'user_current',
          name: 'Nguyễn Đức Trí',
          role: HouseholdRole.owner,
          phoneNumber: '+84901234567',
          canReceiveEmergencyCalls: false,
          zoneNotificationPrefs: const {
            'zone_bedroom': true,
            'zone_bathroom': true,
            'zone_stairs': true,
            'zone_living': true,
            'zone_hall': true,
          },
        ),
        HouseholdMember(
          userId: 'user_minh_anh',
          name: 'Nguyễn Minh Anh',
          role: HouseholdRole.member,
          phoneNumber: '+84912345678',
          canReceiveEmergencyCalls: true,
          zoneNotificationPrefs: const {
            'zone_bedroom': true,
            'zone_bathroom': true,
            'zone_stairs': true,
            'zone_living': true,
            'zone_hall': true,
          },
        ),
        HouseholdMember(
          userId: 'user_thu_ha',
          name: 'Trần Thu Hà',
          role: HouseholdRole.member,
          phoneNumber: '+84987654321',
          canReceiveEmergencyCalls: true,
          zoneNotificationPrefs: const {
            'zone_bedroom': false,
            'zone_bathroom': false,
            'zone_stairs': true,
            'zone_living': true,
            'zone_hall': true,
          },
        ),
      ]);

  final StreamController<bool> _linkedController =
      StreamController<bool>.broadcast();
  final StreamController<List<HouseholdMember>> _membersController =
      StreamController<List<HouseholdMember>>.broadcast();

  bool _linked = true;
  List<HouseholdMember> _members;
  bool _disposed = false;

  @override
  Future<void> linkWithPhone(String phoneNumber) async {
    _linked = true;
    _emitLinked();
  }

  @override
  Future<void> unlink() async {
    _linked = false;
    _emitLinked();
  }

  @override
  Future<void> updateZonePreference(
    String userId,
    String zoneId,
    bool enabled,
  ) async {
    final memberIndex = _members.indexWhere(
      (member) => member.userId == userId,
    );
    if (memberIndex == -1) {
      return;
    }

    final current = _members[memberIndex];
    final preferences = Map<String, bool>.of(current.zoneNotificationPrefs)
      ..[zoneId] = enabled;
    final updated = HouseholdMember(
      userId: current.userId,
      name: current.name,
      role: current.role,
      phoneNumber: current.phoneNumber,
      canReceiveEmergencyCalls: current.canReceiveEmergencyCalls,
      zoneNotificationPrefs: preferences,
    );
    final members = List<HouseholdMember>.of(_members)..[memberIndex] = updated;
    _members = List.unmodifiable(members);
    _emitMembers();
  }

  @override
  Stream<bool> watchLinkedState() => _streamCurrentAndUpdates(
    currentValue: () => _linked,
    updates: _linkedController.stream,
  );

  @override
  Stream<List<HouseholdMember>> watchMembers() => _streamCurrentAndUpdates(
    currentValue: _memberSnapshot,
    updates: _membersController.stream,
  );

  Future<void> dispose() async {
    if (_disposed) {
      return;
    }
    _disposed = true;
    await Future.wait([_linkedController.close(), _membersController.close()]);
  }

  void _emitLinked() {
    if (!_disposed) {
      _linkedController.add(_linked);
    }
  }

  void _emitMembers() {
    if (!_disposed) {
      _membersController.add(_memberSnapshot());
    }
  }

  List<HouseholdMember> _memberSnapshot() => List.unmodifiable(_members);

  Stream<T> _streamCurrentAndUpdates<T>({
    required T Function() currentValue,
    required Stream<T> updates,
  }) => Stream<T>.multi((controller) {
    controller.add(currentValue());
    final subscription = updates.listen(
      controller.add,
      onError: controller.addError,
      onDone: controller.close,
    );
    controller.onCancel = subscription.cancel;
  });
}
