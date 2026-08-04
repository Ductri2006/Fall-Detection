import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:fall_detection_app/core/theme/app_spacing.dart';
import 'package:fall_detection_app/core/widgets/app_async_view.dart';
import 'package:fall_detection_app/features/household/application/household_providers.dart';
import 'package:fall_detection_app/features/household/domain/household_member.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

class EmergencyBottomSheet extends ConsumerWidget {
  const EmergencyBottomSheet({
    required this.onContactSelected,
    this.onDialerOpened,
    this.onOutcomeRequested,
    this.currentUserId = 'user_current',
    super.key,
  });

  final Future<void> Function(String target, String phoneNumber)
  onContactSelected;
  final Future<void> Function(String target, String phoneNumber)?
  onDialerOpened;
  final Future<void> Function(String target, String phoneNumber)?
  onOutcomeRequested;
  final String currentUserId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final membersAsync = ref.watch(householdMembersProvider);
    final dialer = ref.watch(dialerAdapterProvider);

    return SafeArea(
      child: SingleChildScrollView(
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.x2),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Handle bar
              Center(
                child: Container(
                  width: 40,
                  height: 4,
                  decoration: BoxDecoration(
                    color: AppColors.grayMuted,
                    borderRadius: BorderRadius.circular(2),
                  ),
                ),
              ),
              const SizedBox(height: AppSpacing.x2),

              // Title
              const Text(
                'Danh sách liên hệ khẩn cấp',
                style: TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w700,
                  color: AppColors.textPrimary,
                ),
              ),
              const SizedBox(height: AppSpacing.x1),
              const Text(
                'Chọn người thân hoặc dịch vụ cấp cứu để liên hệ mở ứng dụng gọi điện.',
                style: TextStyle(fontSize: 13, color: AppColors.textSecondary),
              ),
              const SizedBox(height: AppSpacing.x2),

              // Item 1: Gọi cấp cứu 115
              Card(
                color: AppColors.redSurfaceHelp,
                elevation: 0,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(AppSpacing.controlRadius),
                  side: const BorderSide(
                    color: AppColors.redAccent,
                    width: 1.5,
                  ),
                ),
                child: ListTile(
                  leading: Container(
                    padding: const EdgeInsets.all(8),
                    decoration: const BoxDecoration(
                      color: AppColors.redAccent,
                      shape: BoxShape.circle,
                    ),
                    child: const Icon(
                      Icons.local_hospital,
                      color: Colors.white,
                      size: 20,
                    ),
                  ),
                  title: const Text(
                    'Gọi cấp cứu 115',
                    style: TextStyle(
                      fontWeight: FontWeight.w700,
                      color: AppColors.redInk,
                    ),
                  ),
                  subtitle: const Text(
                    'Trung tâm cấp cứu y tế • 115',
                    style: TextStyle(fontSize: 12, color: AppColors.redInk),
                  ),
                  trailing: const Icon(Icons.phone, color: AppColors.redAccent),
                  onTap: () async {
                    Navigator.of(context).pop();
                    await onContactSelected('115', '115');
                    final opened = await dialer.openDialer('115');
                    if (opened) {
                      await onDialerOpened?.call('115', '115');
                    }
                    await onOutcomeRequested?.call('115', '115');
                  },
                ),
              ),

              const SizedBox(height: AppSpacing.x2),
              const Text(
                'Người thân hỗ trợ khẩn cấp',
                style: TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w600,
                  color: AppColors.textSecondary,
                ),
              ),
              const SizedBox(height: AppSpacing.x1),

              // Item 2...N: Household members list with canReceiveEmergencyCalls == true
              AppAsyncView<List<HouseholdMember>>(
                value: membersAsync,
                builder: (members) {
                  final eligibleMembers = members
                      .where(
                        (m) =>
                            m.canReceiveEmergencyCalls &&
                            m.userId != currentUserId,
                      )
                      .toList();

                  if (eligibleMembers.isEmpty) {
                    return const Padding(
                      padding: EdgeInsets.symmetric(vertical: AppSpacing.x2),
                      child: Text(
                        'Chưa có người thân nào cài đặt nhận cuộc gọi khẩn cấp.',
                        style: TextStyle(color: AppColors.textSecondary),
                      ),
                    );
                  }

                  return ListView.separated(
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    itemCount: eligibleMembers.length,
                    separatorBuilder: (_, _) =>
                        const SizedBox(height: AppSpacing.x1),
                    itemBuilder: (context, index) {
                      final member = eligibleMembers[index];
                      final roleLabel = member.role == HouseholdRole.owner
                          ? 'Chủ hộ'
                          : 'Thành viên';

                      return Card(
                        elevation: 0,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(
                            AppSpacing.controlRadius,
                          ),
                          side: const BorderSide(color: AppColors.graySurface),
                        ),
                        child: ListTile(
                          leading: CircleAvatar(
                            backgroundColor: AppColors.primaryTeal.withValues(
                              alpha: 0.1,
                            ),
                            child: Text(
                              member.name.characters.first,
                              style: const TextStyle(
                                color: AppColors.primaryTeal,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                          ),
                          title: Text(
                            member.name,
                            style: const TextStyle(
                              fontWeight: FontWeight.w600,
                              color: AppColors.textPrimary,
                            ),
                          ),
                          subtitle: Text(
                            '$roleLabel • ${member.phoneNumber}',
                            style: const TextStyle(
                              fontSize: 12,
                              color: AppColors.textSecondary,
                            ),
                          ),
                          trailing: const Icon(
                            Icons.phone_outlined,
                            color: AppColors.primaryAction,
                          ),
                          onTap: () async {
                            Navigator.of(context).pop();
                            await onContactSelected(
                              member.userId,
                              member.phoneNumber,
                            );
                            final opened = await dialer.openDialer(
                              member.phoneNumber,
                            );
                            if (opened) {
                              await onDialerOpened?.call(
                                member.userId,
                                member.phoneNumber,
                              );
                            }
                            await onOutcomeRequested?.call(
                              member.userId,
                              member.phoneNumber,
                            );
                          },
                        ),
                      );
                    },
                  );
                },
              ),
            ],
          ),
        ),
      ),
    );
  }
}
