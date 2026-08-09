import 'package:fall_detection_app/features/household/domain/household_member.dart';

abstract interface class HouseholdRepository {
  Stream<bool> watchLinkedState();

  Stream<List<HouseholdMember>> watchMembers();

  Future<void> linkWithPhone(String phoneNumber);

  Future<void> updateZonePreference(String userId, String zoneId, bool enabled);

  Future<void> unlink();
}
