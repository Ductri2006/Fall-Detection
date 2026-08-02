enum HouseholdRole { owner, member }

class HouseholdMember {
  const HouseholdMember({
    required this.userId,
    required this.name,
    required this.role,
    required this.phoneNumber,
    required this.canReceiveEmergencyCalls,
    required this.zoneNotificationPrefs,
  });

  final String userId;
  final String name;
  final HouseholdRole role;
  final String phoneNumber;
  final bool canReceiveEmergencyCalls;
  final Map<String, bool> zoneNotificationPrefs;
}
