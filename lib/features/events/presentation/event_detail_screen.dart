import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:fall_detection_app/core/theme/app_spacing.dart';
import 'package:fall_detection_app/core/widgets/app_async_view.dart';
import 'package:fall_detection_app/core/widgets/empty_state.dart';
import 'package:fall_detection_app/core/widgets/snapshot_fallback.dart';
import 'package:fall_detection_app/features/cameras/application/camera_providers.dart';
import 'package:fall_detection_app/features/events/application/event_providers.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/domain/fall_event_action.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/status_badge.dart';
import 'package:fall_detection_app/features/household/application/household_providers.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';

class EventDetailScreen extends ConsumerWidget {
  const EventDetailScreen({required this.eventId, super.key});

  final String eventId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final eventAsync = ref.watch(eventByIdProvider(eventId));
    final actionsAsync = ref.watch(eventActionsProvider(eventId));

    return Scaffold(
      appBar: AppBar(title: const Text('Chi tiết sự kiện')),
      body: AppAsyncView<FallEvent?>(
        value: eventAsync,
        onRetry: () => ref.invalidate(eventByIdProvider(eventId)),
        builder: (event) {
          if (event == null) {
            return const EmptyState(
              title: 'Không tìm thấy sự kiện',
              message: 'Sự kiện không tồn tại hoặc đã bị gỡ khỏi hệ thống.',
              icon: Icons.event_busy_outlined,
            );
          }

          final cameraAsync = ref.watch(cameraByIdProvider(event.cameraId));
          final dateFormat = DateFormat('HH:mm - dd/MM/yyyy');
          final confidencePct = (event.confidence * 100).toInt();

          return SingleChildScrollView(
            padding: const EdgeInsets.all(AppSpacing.x2),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // 1. Header with StatusBadge & Info
                Card(
                  elevation: 0,
                  margin: EdgeInsets.zero,
                  color: AppColors.surface,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
                    side: const BorderSide(color: AppColors.graySurface),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.all(AppSpacing.x2),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        _ResponsiveDetailHeader(event: event),
                        const SizedBox(height: 6),
                        cameraAsync.when(
                          data: (cam) => Text(
                            cam?.name ?? 'Camera ${event.cameraId}',
                            style: const TextStyle(
                              fontSize: 14,
                              color: AppColors.textSecondary,
                            ),
                          ),
                          loading: () => const Text('Camera...'),
                          error: (_, _) => const Text('Camera'),
                        ),
                        const SizedBox(height: 8),
                        _ResponsiveDetailMetadata(
                          timestamp: dateFormat.format(
                            event.timestamp.toLocal(),
                          ),
                          confidencePct: confidencePct,
                        ),
                      ],
                    ),
                  ),
                ),

                const SizedBox(height: AppSpacing.x2),

                // 2. 16:9 Snapshot viewport
                ClipRRect(
                  borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
                  child: AspectRatio(
                    aspectRatio: 16 / 9,
                    child: SnapshotFallback(
                      assetPath: event.snapshotAssetPath,
                      borderRadius: AppSpacing.cardRadius,
                    ),
                  ),
                ),

                const SizedBox(height: AppSpacing.x3),

                // 3. Chronological Audit Action Log Timeline
                const Text(
                  'Lịch sử thao tác',
                  style: TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w700,
                    color: AppColors.textPrimary,
                  ),
                ),
                const SizedBox(height: AppSpacing.x1),

                AppAsyncView<List<FallEventAction>>(
                  value: actionsAsync,
                  builder: (actions) {
                    if (actions.isEmpty) {
                      return const Padding(
                        padding: EdgeInsets.symmetric(vertical: AppSpacing.x2),
                        child: Text(
                          'Chưa có nhật ký thao tác nào.',
                          style: TextStyle(color: AppColors.textSecondary),
                        ),
                      );
                    }

                    return ListView.separated(
                      shrinkWrap: true,
                      physics: const NeverScrollableScrollPhysics(),
                      itemCount: actions.length,
                      separatorBuilder: (_, _) =>
                          const SizedBox(height: AppSpacing.x1),
                      itemBuilder: (context, index) {
                        final action = actions[index];
                        return _AuditActionTile(action: action);
                      },
                    );
                  },
                ),

                const SizedBox(height: AppSpacing.x3),
              ],
            ),
          );
        },
      ),
    );
  }
}

class _AuditActionTile extends ConsumerWidget {
  const _AuditActionTile({required this.action});

  final FallEventAction action;

  String _resolveTargetName(WidgetRef ref, String? target) {
    if (target == null || target.trim().isEmpty) return '';
    if (target == '115') return 'Cấp cứu 115';

    final membersAsync = ref.watch(householdMembersProvider);
    final members = membersAsync.value ?? [];

    for (final member in members) {
      if (member.userId == target || member.phoneNumber == target) {
        return member.name;
      }
    }
    return target;
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final timeFormat = DateFormat('HH:mm:ss - dd/MM/yyyy');
    final targetName = _resolveTargetName(ref, action.contactTarget);

    IconData iconData;
    Color iconColor;
    String description;

    switch (action.type) {
      case FallEventActionType.markedNeedsHelp:
        iconData = Icons.warning_rounded;
        iconColor = AppColors.redAccent;
        description = 'Phát thông báo cần hỗ trợ khẩn cấp';
      case FallEventActionType.contactSelected:
        iconData = Icons.phone_forwarded_rounded;
        iconColor = AppColors.amberAccent;
        description = 'Đã chọn liên hệ: $targetName';
      case FallEventActionType.dialerOpened:
        iconData = Icons.dialpad_rounded;
        iconColor = AppColors.primaryTeal;
        description = 'Đã mở ứng dụng gọi điện cho $targetName';
      case FallEventActionType.contactOutcomeRecorded:
        final reached = action.contactOutcome == ContactOutcome.reached;
        iconData = reached ? Icons.phone_callback : Icons.phone_missed;
        iconColor = reached ? AppColors.greenAccent : AppColors.redAccent;
        description = reached
            ? 'Đã liên lạc thành công với $targetName'
            : 'Chưa liên lạc được với $targetName';
      case FallEventActionType.confirmedSafe:
        iconData = Icons.check_circle_rounded;
        iconColor = AppColors.greenAccent;
        description = 'Xác nhận người thân an toàn';
      case FallEventActionType.falseAlarm:
        iconData = Icons.cancel_rounded;
        iconColor = AppColors.grayAccent;
        description = 'Xác nhận báo giả';
      case FallEventActionType.undidDirectConfirmedSafe:
        iconData = Icons.undo_rounded;
        iconColor = AppColors.amberAccent;
        description = 'Hoàn tác xác nhận an toàn trực tiếp';
    }

    return Container(
      padding: const EdgeInsets.all(AppSpacing.x2),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(AppSpacing.controlRadius),
        border: Border.all(color: AppColors.graySurface),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            padding: const EdgeInsets.all(6),
            decoration: BoxDecoration(
              color: iconColor.withValues(alpha: 0.15),
              shape: BoxShape.circle,
            ),
            child: Icon(iconData, color: iconColor, size: 18),
          ),
          const SizedBox(width: AppSpacing.x1),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  description,
                  style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                    color: AppColors.textPrimary,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  'Thực hiện bởi: ${action.actorId} • ${timeFormat.format(action.timestamp.toLocal())}',
                  style: const TextStyle(
                    fontSize: 12,
                    color: AppColors.textSecondary,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _ResponsiveDetailHeader extends StatelessWidget {
  const _ResponsiveDetailHeader({required this.event});

  final FallEvent event;

  @override
  Widget build(BuildContext context) {
    final zoneName = Text(
      event.zoneName,
      style: const TextStyle(
        fontSize: 18,
        fontWeight: FontWeight.w700,
        color: AppColors.textPrimary,
      ),
    );
    final badge = StatusBadge(
      status: event.status,
      reviewContext: event.status == FallEventStatus.pending,
    );

    return LayoutBuilder(
      builder: (context, constraints) {
        final compact =
            constraints.maxWidth < 360 ||
            MediaQuery.textScalerOf(context).scale(18) >= 27;
        if (compact) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [zoneName, const SizedBox(height: 8), badge],
          );
        }
        return Row(
          children: [
            Expanded(child: zoneName),
            const SizedBox(width: 8),
            badge,
          ],
        );
      },
    );
  }
}

class _ResponsiveDetailMetadata extends StatelessWidget {
  const _ResponsiveDetailMetadata({
    required this.timestamp,
    required this.confidencePct,
  });

  final String timestamp;
  final int confidencePct;

  @override
  Widget build(BuildContext context) {
    final time = Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        const Icon(
          Icons.access_time_rounded,
          size: 14,
          color: AppColors.grayAccent,
        ),
        const SizedBox(width: 4),
        Flexible(
          child: Text(
            timestamp,
            style: const TextStyle(
              fontSize: 13,
              color: AppColors.textSecondary,
            ),
          ),
        ),
      ],
    );
    final confidence = Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: AppColors.primaryTeal.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(6),
      ),
      child: Text(
        'Độ tin cậy: $confidencePct%',
        style: const TextStyle(
          fontSize: 12,
          fontWeight: FontWeight.w600,
          color: AppColors.primaryTeal,
        ),
      ),
    );

    return LayoutBuilder(
      builder: (context, constraints) {
        final compact =
            constraints.maxWidth < 360 ||
            MediaQuery.textScalerOf(context).scale(13) >= 19.5;
        if (compact) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [time, const SizedBox(height: 8), confidence],
          );
        }
        return Row(
          children: [
            Expanded(child: time),
            const SizedBox(width: 8),
            confidence,
          ],
        );
      },
    );
  }
}
