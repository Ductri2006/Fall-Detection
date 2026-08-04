import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:fall_detection_app/core/theme/app_spacing.dart';
import 'package:fall_detection_app/features/events/application/event_controller.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/domain/fall_event_action.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/emergency_bottom_sheet.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

Future<void> _showContactOutcomeDialog(
  BuildContext context,
  EventController controller,
  String eventId,
  String actorId,
  String target,
) async {
  await showDialog<void>(
    context: context,
    builder: (dialogContext) => AlertDialog(
      title: const Text('Kết quả liên hệ'),
      content: const Text(
        'Bạn có liên lạc thành công với người thân / dịch vụ cấp cứu không?',
      ),
      actions: [
        TextButton(
          onPressed: () async {
            Navigator.of(dialogContext).pop();
            await controller.recordContactOutcome(
              eventId,
              actorId,
              target,
              ContactOutcome.notReached,
            );
          },
          child: const Text('Chưa liên hệ được'),
        ),
        FilledButton(
          onPressed: () async {
            Navigator.of(dialogContext).pop();
            await controller.recordContactOutcome(
              eventId,
              actorId,
              target,
              ContactOutcome.reached,
            );
          },
          style: FilledButton.styleFrom(
            backgroundColor: AppColors.primaryAction,
          ),
          child: const Text('Đã liên hệ được'),
        ),
      ],
    ),
  );
}

class DecisionCards extends ConsumerWidget {
  const DecisionCards({
    required this.event,
    this.actorId = 'user_current',
    super.key,
  });

  final FallEvent event;
  final String actorId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final busyEventIds = ref.watch(eventControllerProvider);
    final isBusy = busyEventIds.contains(event.eventId);

    if (event.status == FallEventStatus.needsHelp) {
      return _NeedsHelpActiveCard(
        event: event,
        actorId: actorId,
        isBusy: isBusy,
      );
    }

    if (event.status == FallEventStatus.pending) {
      return _PendingDecisionCards(
        event: event,
        actorId: actorId,
        isBusy: isBusy,
      );
    }

    // Handled / resolved status display (confirmedSafe or falseAlarm)
    final isSafe = event.status == FallEventStatus.confirmedSafe;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(AppSpacing.x2),
      decoration: BoxDecoration(
        color: isSafe ? AppColors.greenSurface : AppColors.graySurface,
        borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
      ),
      child: Row(
        children: [
          Icon(
            isSafe ? Icons.check_circle_rounded : Icons.cancel_rounded,
            color: isSafe ? AppColors.greenAccent : AppColors.grayAccent,
            size: 24,
          ),
          const SizedBox(width: AppSpacing.x1),
          Text(
            isSafe
                ? 'Sự cố đã được xác nhận an toàn'
                : 'Sự cố đã được ghi nhận là báo giả',
            style: TextStyle(
              fontSize: 14,
              fontWeight: FontWeight.w600,
              color: isSafe ? AppColors.greenInk : AppColors.grayInk,
            ),
          ),
        ],
      ),
    );
  }
}

/// Vertically stacked Decision Cards for pending events.
class _PendingDecisionCards extends ConsumerWidget {
  const _PendingDecisionCards({
    required this.event,
    required this.actorId,
    required this.isBusy,
  });

  final FallEvent event;
  final String actorId;
  final bool isBusy;

  void _showEmergencyBottomSheet(BuildContext context, WidgetRef ref) {
    final controller = ref.read(eventControllerProvider.notifier);
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(
          top: Radius.circular(AppSpacing.cardRadius),
        ),
      ),
      builder: (modalContext) {
        return EmergencyBottomSheet(
          currentUserId: actorId,
          onContactSelected: (target, phoneNumber) async {
            if (event.status == FallEventStatus.pending) {
              // First contact tap: atomic pending -> needsHelp mutation
              await controller.markNeedsHelpAndSelectContact(
                event.eventId,
                actorId,
                target,
              );
            } else {
              // Subsequent contact attempts
              await controller.recordContactSelected(
                event.eventId,
                actorId,
                target,
              );
            }
          },
          onDialerOpened: (target, phoneNumber) async {
            await controller.recordDialerOpened(event.eventId, actorId, target);
          },
          onOutcomeRequested: (target, phoneNumber) async {
            if (context.mounted) {
              await _showContactOutcomeDialog(
                context,
                controller,
                event.eventId,
                actorId,
                target,
              );
            }
          },
        );
      },
    );
  }

  Future<void> _handleConfirmSafe(BuildContext context, WidgetRef ref) async {
    final controller = ref.read(eventControllerProvider.notifier);
    await controller.confirmSafeFromPending(event.eventId, actorId);

    if (!context.mounted) return;

    // Show 3.5-second Undo SnackBar ONLY for direct pending -> confirmedSafe transition
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: const Text('Đã xác nhận người thân an toàn'),
        duration: const Duration(milliseconds: 3500),
        action: SnackBarAction(
          label: 'Hoàn tác',
          textColor: AppColors.amberSurface,
          onPressed: () async {
            await controller.undoDirectConfirmedSafe(event.eventId, actorId);
          },
        ),
      ),
    );
  }

  Future<void> _handleFalseAlarm(WidgetRef ref) async {
    final controller = ref.read(eventControllerProvider.notifier);
    await controller.markFalseAlarm(event.eventId, actorId);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return Column(
      children: [
        // Card 1: Cần trợ giúp
        _DecisionCardTile(
          title: 'Cần trợ giúp',
          subtitle: 'Phát hiện sự cố, mở danh sách gọi người thân hoặc 115',
          icon: Icons.warning_amber_rounded,
          backgroundColor: AppColors.redSurfaceHelp,
          borderColor: AppColors.redAccent,
          iconBackgroundColor: AppColors.redAccent,
          textColor: AppColors.redInk,
          isEnabled: !isBusy,
          onTap: () => _showEmergencyBottomSheet(context, ref),
        ),
        const SizedBox(height: AppSpacing.x1),

        // Card 2: Người thân an toàn
        _DecisionCardTile(
          title: 'Người thân an toàn',
          subtitle: 'Xác nhận người thân không bị ảnh hưởng',
          icon: Icons.check_circle_outline_rounded,
          backgroundColor: AppColors.greenSurface,
          borderColor: AppColors.greenAccent,
          iconBackgroundColor: AppColors.greenAccent,
          textColor: AppColors.greenInk,
          isEnabled: !isBusy,
          onTap: () => _handleConfirmSafe(context, ref),
        ),
        const SizedBox(height: AppSpacing.x1),

        // Card 3: Đây là báo giả
        _DecisionCardTile(
          title: 'Đây là báo giả',
          subtitle: 'Hệ thống nhận diện nhầm hình ảnh hoặc cử động',
          icon: Icons.cancel_outlined,
          backgroundColor: AppColors.graySurface,
          borderColor: AppColors.grayAccent.withValues(alpha: 0.4),
          iconBackgroundColor: AppColors.grayAccent,
          textColor: AppColors.grayInk,
          isEnabled: !isBusy,
          onTap: () => _handleFalseAlarm(ref),
        ),
      ],
    );
  }
}

/// Active escalation status view for needsHelp events.
class _NeedsHelpActiveCard extends ConsumerWidget {
  const _NeedsHelpActiveCard({
    required this.event,
    required this.actorId,
    required this.isBusy,
  });

  final FallEvent event;
  final String actorId;
  final bool isBusy;

  void _reopenEmergencySheet(BuildContext context, WidgetRef ref) {
    final controller = ref.read(eventControllerProvider.notifier);
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(
          top: Radius.circular(AppSpacing.cardRadius),
        ),
      ),
      builder: (modalContext) {
        return EmergencyBottomSheet(
          currentUserId: actorId,
          onContactSelected: (target, phoneNumber) async {
            // Subsequent contact attempt on needsHelp
            await controller.recordContactSelected(
              event.eventId,
              actorId,
              target,
            );
          },
          onDialerOpened: (target, phoneNumber) async {
            await controller.recordDialerOpened(event.eventId, actorId, target);
          },
          onOutcomeRequested: (target, phoneNumber) async {
            if (context.mounted) {
              await _showContactOutcomeDialog(
                context,
                controller,
                event.eventId,
                actorId,
                target,
              );
            }
          },
        );
      },
    );
  }

  Future<void> _handleConfirmSafeAfterHelp(WidgetRef ref) async {
    final controller = ref.read(eventControllerProvider.notifier);
    // Confirm safe after help (NO Undo snackbar!)
    await controller.confirmSafeAfterHelp(event.eventId, actorId);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(AppSpacing.x2),
      decoration: BoxDecoration(
        color: AppColors.redSurfaceHelp,
        borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
        border: Border.all(color: AppColors.redAccent, width: 1.5),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.all(8),
                decoration: const BoxDecoration(
                  color: AppColors.redAccent,
                  shape: BoxShape.circle,
                ),
                child: const Icon(
                  Icons.warning_rounded,
                  color: Colors.white,
                  size: 20,
                ),
              ),
              const SizedBox(width: AppSpacing.x1),
              const Expanded(
                child: Text(
                  'Đang xử lý khẩn cấp',
                  style: TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w700,
                    color: AppColors.redInk,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.x1),
          const Text(
            'Hệ thống đang hỗ trợ kết nối người thân. Sau khi đã hỗ trợ xong, hãy xác nhận người thân an toàn.',
            style: TextStyle(fontSize: 13, color: AppColors.redInk),
          ),
          const SizedBox(height: AppSpacing.x2),

          // Re-call / additional contact button
          OutlinedButton.icon(
            onPressed: isBusy
                ? null
                : () => _reopenEmergencySheet(context, ref),
            icon: const Icon(Icons.phone_in_talk, size: 18),
            label: const Text('Gọi lại cho người thân / 115'),
            style: OutlinedButton.styleFrom(
              foregroundColor: AppColors.redInk,
              side: const BorderSide(color: AppColors.redAccent),
              minimumSize: const Size(
                double.infinity,
                AppSpacing.minTouchTarget,
              ),
            ),
          ),
          const SizedBox(height: AppSpacing.x1),

          // Resolution action: Đã hỗ trợ xong — người thân an toàn
          ElevatedButton.icon(
            onPressed: isBusy ? null : () => _handleConfirmSafeAfterHelp(ref),
            icon: const Icon(Icons.check_circle_outline, size: 20),
            label: const Text('Đã hỗ trợ xong — người thân an toàn'),
            style: ElevatedButton.styleFrom(
              backgroundColor: AppColors.greenAccent,
              foregroundColor: Colors.white,
              elevation: 0,
              minimumSize: const Size(
                double.infinity,
                AppSpacing.emergencyTouchTarget,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// Reusable Decision Card Tile widget.
class _DecisionCardTile extends StatelessWidget {
  const _DecisionCardTile({
    required this.title,
    required this.subtitle,
    required this.icon,
    required this.backgroundColor,
    required this.borderColor,
    required this.iconBackgroundColor,
    required this.textColor,
    required this.isEnabled,
    required this.onTap,
  });

  final String title;
  final String subtitle;
  final IconData icon;
  final Color backgroundColor;
  final Color borderColor;
  final Color iconBackgroundColor;
  final Color textColor;
  final bool isEnabled;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      enabled: isEnabled,
      label: '$title. $subtitle',
      child: Card(
        elevation: 0,
        margin: EdgeInsets.zero,
        color: backgroundColor,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
          side: BorderSide(color: borderColor, width: 1.5),
        ),
        child: InkWell(
          onTap: isEnabled ? onTap : null,
          borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
          child: Padding(
            padding: const EdgeInsets.all(AppSpacing.x2),
            child: Row(
              children: [
                Container(
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: iconBackgroundColor,
                    shape: BoxShape.circle,
                  ),
                  child: Icon(icon, color: Colors.white, size: 22),
                ),
                const SizedBox(width: AppSpacing.x2),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        title,
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w700,
                          color: textColor,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        subtitle,
                        style: TextStyle(fontSize: 12, color: textColor),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: AppSpacing.x1),
                Icon(Icons.chevron_right_rounded, color: textColor),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
