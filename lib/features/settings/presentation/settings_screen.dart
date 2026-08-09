import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:fall_detection_app/core/theme/app_spacing.dart';
import 'package:fall_detection_app/core/widgets/app_async_view.dart';
import 'package:fall_detection_app/features/household/application/household_providers.dart';
import 'package:fall_detection_app/features/household/domain/household_member.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  static const _zoneNames = <String, String>{
    'zone_bedroom': 'Phòng ngủ',
    'zone_bathroom': 'Phòng tắm',
    'zone_stairs': 'Cầu thang',
    'zone_living': 'Phòng khách',
    'zone_hall': 'Hành lang',
  };

  void _showInviteDialog(BuildContext context) {
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Mời thành viên mới'),
        content: const Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Chia sẻ mã liên kết bên dưới để thêm thành viên vào gia đình:',
            ),
            SizedBox(height: 12),
            SelectableText(
              'WARM-GUARD-8899',
              style: TextStyle(
                fontSize: 20,
                fontWeight: FontWeight.w700,
                letterSpacing: 2.0,
                color: AppColors.primaryAction,
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Đóng'),
          ),
        ],
      ),
    );
  }

  void _showTelegramGuidance(BuildContext context) {
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Tích hợp Bot Telegram'),
        content: const Text(
          'Để nhận thông báo té ngã khẩn cấp qua Telegram:\n\n'
          '1. Mở Telegram và tìm kiếm bot @WarmGuardianBot\n'
          '2. Bấm Start và nhập mã xác thực hộ gia đình của bạn.\n'
          '3. Hệ thống sẽ tự động gửi tin nhắn kèm hình ảnh cảnh báo khi phát hiện sự cố.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Đã hiểu'),
          ),
        ],
      ),
    );
  }

  void _showLogoutConfirmation(BuildContext context, WidgetRef ref) {
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Đăng xuất'),
        content: const Text(
          'Bạn có chắc chắn muốn đăng xuất và hủy liên kết hộ gia đình này không?',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Hủy'),
          ),
          FilledButton(
            onPressed: () async {
              Navigator.of(context).pop();
              await ref.read(householdRepositoryProvider).unlink();
            },
            style: FilledButton.styleFrom(backgroundColor: AppColors.redAccent),
            child: const Text('Đăng xuất'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final membersAsync = ref.watch(householdMembersProvider);

    return Scaffold(
      appBar: AppBar(title: const Text('Cài đặt')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(AppSpacing.x2),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // 1. Household Members Section
            _SectionHeader(
              title: 'Thành viên hộ gia đình',
              action: TextButton.icon(
                onPressed: () => _showInviteDialog(context),
                icon: const Icon(Icons.person_add_outlined, size: 18),
                label: const Text('Mời thành viên'),
              ),
            ),
            const SizedBox(height: 4),

            AppAsyncView<List<HouseholdMember>>(
              value: membersAsync,
              onRetry: () => ref.invalidate(householdMembersProvider),
              builder: (members) {
                if (members.isEmpty) {
                  return const _EmptySettingsCard(
                    message: 'Chưa có thành viên hộ gia đình.',
                  );
                }
                return Card(
                  elevation: 0,
                  margin: EdgeInsets.zero,
                  color: AppColors.surface,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
                    side: const BorderSide(color: AppColors.graySurface),
                  ),
                  child: ListView.separated(
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    itemCount: members.length,
                    separatorBuilder: (_, _) => const Divider(
                      height: 1,
                      indent: 16,
                      endIndent: 16,
                      color: AppColors.graySurface,
                    ),
                    itemBuilder: (context, index) {
                      final member = members[index];
                      final isOwner = member.role == HouseholdRole.owner;
                      return ListTile(
                        leading: CircleAvatar(
                          backgroundColor: isOwner
                              ? AppColors.primaryTeal.withValues(alpha: 0.15)
                              : AppColors.graySurface,
                          child: Icon(
                            isOwner
                                ? Icons.star_rounded
                                : Icons.person_outline_rounded,
                            color: isOwner
                                ? AppColors.primaryTeal
                                : AppColors.grayInk,
                          ),
                        ),
                        title: Text(
                          member.name,
                          style: const TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.w600,
                            color: AppColors.textPrimary,
                          ),
                        ),
                        subtitle: Text(
                          '${isOwner ? "Chủ hộ" : "Thành viên"} • ${member.phoneNumber}',
                          style: const TextStyle(
                            fontSize: 13,
                            color: AppColors.textSecondary,
                          ),
                        ),
                        trailing: member.canReceiveEmergencyCalls
                            ? const Chip(
                                label: Text(
                                  'Cấp cứu',
                                  style: TextStyle(
                                    fontSize: 11,
                                    color: AppColors.greenInk,
                                  ),
                                ),
                                backgroundColor: AppColors.greenSurface,
                                padding: EdgeInsets.zero,
                              )
                            : null,
                      );
                    },
                  ),
                );
              },
            ),

            const SizedBox(height: AppSpacing.x3),

            // 2. Zone Notification Preferences Section
            const _SectionHeader(title: 'Thông báo theo khu vực'),
            const SizedBox(height: 4),

            AppAsyncView<List<HouseholdMember>>(
              value: membersAsync,
              builder: (members) {
                if (members.isEmpty) {
                  return const _EmptySettingsCard(
                    message: 'Chưa có thành viên để cấu hình thông báo.',
                  );
                }
                final currentMember = members.firstWhere(
                  (m) => m.userId == 'user_current',
                  orElse: () => members.first,
                );

                return Card(
                  elevation: 0,
                  margin: EdgeInsets.zero,
                  color: AppColors.surface,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
                    side: const BorderSide(color: AppColors.graySurface),
                  ),
                  child: Column(
                    children: _zoneNames.entries.map((entry) {
                      final zoneId = entry.key;
                      final zoneName = entry.value;
                      final isEnabled =
                          currentMember.zoneNotificationPrefs[zoneId] ?? true;

                      return SwitchListTile(
                        title: Text(
                          zoneName,
                          style: const TextStyle(
                            fontSize: 16,
                            color: AppColors.textPrimary,
                          ),
                        ),
                        subtitle: Text(
                          isEnabled
                              ? 'Nhận thông báo sự cố té ngã tại $zoneName'
                              : 'Tắt thông báo tại $zoneName',
                          style: const TextStyle(
                            fontSize: 13,
                            color: AppColors.textSecondary,
                          ),
                        ),
                        value: isEnabled,
                        activeThumbColor: AppColors.primaryAction,
                        onChanged: (enabled) {
                          ref
                              .read(householdRepositoryProvider)
                              .updateZonePreference(
                                currentMember.userId,
                                zoneId,
                                enabled,
                              );
                        },
                      );
                    }).toList(),
                  ),
                );
              },
            ),

            const SizedBox(height: AppSpacing.x3),

            // 3. Integrations Section
            const _SectionHeader(title: 'Tích hợp & Tiện ích'),
            const SizedBox(height: 4),

            Card(
              elevation: 0,
              margin: EdgeInsets.zero,
              color: AppColors.surface,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
                side: const BorderSide(color: AppColors.graySurface),
              ),
              child: ListTile(
                leading: const Icon(
                  Icons.send_rounded,
                  color: AppColors.primaryTeal,
                ),
                title: const Text(
                  'Kết nối Telegram Bot',
                  style: TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w600,
                    color: AppColors.textPrimary,
                  ),
                ),
                subtitle: const Text(
                  'Nhận tin nhắn cảnh báo trực tiếp qua Telegram',
                  style: TextStyle(
                    fontSize: 13,
                    color: AppColors.textSecondary,
                  ),
                ),
                trailing: const Icon(Icons.chevron_right_rounded),
                onTap: () => _showTelegramGuidance(context),
              ),
            ),

            const SizedBox(height: AppSpacing.x4),

            // 4. Logout Section
            SizedBox(
              width: double.infinity,
              child: OutlinedButton(
                onPressed: () => _showLogoutConfirmation(context, ref),
                style: OutlinedButton.styleFrom(
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.x2,
                    vertical: AppSpacing.x1,
                  ),
                  minimumSize: const Size(0, 48),
                  side: const BorderSide(color: AppColors.redAccent),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(
                      AppSpacing.controlRadius,
                    ),
                  ),
                ),
                child: const Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(Icons.logout_rounded, color: AppColors.redAccent),
                    SizedBox(width: AppSpacing.x1),
                    Flexible(
                      child: Text(
                        'Đăng xuất & Hủy liên kết hộ gia đình',
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w600,
                          color: AppColors.redAccent,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),

            const SizedBox(height: AppSpacing.x3),
          ],
        ),
      ),
    );
  }
}

class _SectionHeader extends StatelessWidget {
  const _SectionHeader({required this.title, this.action});

  final String title;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    final titleWidget = Text(
      title,
      style: const TextStyle(
        fontSize: 16,
        fontWeight: FontWeight.w700,
        color: AppColors.textPrimary,
      ),
    );
    if (action == null) return titleWidget;

    return LayoutBuilder(
      builder: (context, constraints) {
        final compact =
            constraints.maxWidth < 360 ||
            MediaQuery.textScalerOf(context).scale(16) >= 24;
        if (compact) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [titleWidget, const SizedBox(height: 4), action!],
          );
        }
        return Row(
          children: [
            Expanded(child: titleWidget),
            const SizedBox(width: AppSpacing.x1),
            action!,
          ],
        );
      },
    );
  }
}

class _EmptySettingsCard extends StatelessWidget {
  const _EmptySettingsCard({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) {
    return Card(
      elevation: 0,
      margin: EdgeInsets.zero,
      color: AppColors.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
        side: const BorderSide(color: AppColors.graySurface),
      ),
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.x2),
        child: Text(
          message,
          style: const TextStyle(color: AppColors.textSecondary),
        ),
      ),
    );
  }
}
