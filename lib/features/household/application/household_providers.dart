import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/household/domain/household_member.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

final householdLinkedProvider = StreamProvider<bool>(
  (ref) => ref.watch(householdRepositoryProvider).watchLinkedState(),
);

final householdMembersProvider = StreamProvider<List<HouseholdMember>>(
  (ref) => ref.watch(householdRepositoryProvider).watchMembers(),
);
