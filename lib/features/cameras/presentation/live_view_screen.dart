import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:fall_detection_app/core/theme/app_spacing.dart';
import 'package:fall_detection_app/core/widgets/app_async_view.dart';
import 'package:fall_detection_app/core/widgets/empty_state.dart';
import 'package:fall_detection_app/core/widgets/snapshot_fallback.dart';
import 'package:fall_detection_app/features/cameras/application/camera_providers.dart';
import 'package:fall_detection_app/features/cameras/domain/camera.dart';
import 'package:fall_detection_app/features/events/application/event_providers.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/active_alert_banner.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/decision_cards.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';

class LiveViewScreen extends ConsumerWidget {
  const LiveViewScreen({required this.cameraId, this.eventId, super.key});

  final String cameraId;
  final String? eventId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final cameraAsync = ref.watch(cameraByIdProvider(cameraId));
    final eventAsync = eventId != null
        ? ref.watch(eventByIdProvider(eventId!))
        : const AsyncValue<FallEvent?>.data(null);

    return Scaffold(
      appBar: AppBar(
        title: cameraAsync.when(
          data: (camera) => Text(camera?.name ?? 'Chi tiết camera'),
          loading: () => const Text('Đang tải...'),
          error: (_, _) => const Text('Chi tiết camera'),
        ),
      ),
      body: AppAsyncView<Camera?>(
        value: cameraAsync,
        onRetry: () => ref.invalidate(cameraByIdProvider(cameraId)),
        builder: (camera) {
          if (camera == null) {
            return const EmptyState(
              title: 'Không tìm thấy camera',
              message: 'Camera không tồn tại hoặc đã bị gỡ khỏi hệ thống.',
              icon: Icons.videocam_off_outlined,
            );
          }

          return SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // 1. Active alert strip if event is active
                _ActiveEventStrip(eventAsync: eventAsync),

                // 2. 16:9 Viewport area
                Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.x2,
                  ),
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
                    child: AspectRatio(
                      aspectRatio: 16 / 9,
                      child: Stack(
                        fit: StackFit.expand,
                        children: [
                          SnapshotFallback(
                            assetPath: camera.lastSnapshotAssetPath,
                            borderRadius: AppSpacing.cardRadius,
                          ),
                          if (camera.isRestrictedZone)
                            Positioned(
                              top: 12,
                              left: 12,
                              child: Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 10,
                                  vertical: 4,
                                ),
                                decoration: BoxDecoration(
                                  color: AppColors.amberSurface,
                                  borderRadius: BorderRadius.circular(8),
                                  border: Border.all(
                                    color: AppColors.amberAccent.withValues(
                                      alpha: 0.5,
                                    ),
                                  ),
                                ),
                                child: const Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    Icon(
                                      Icons.shield_outlined,
                                      size: 14,
                                      color: AppColors.amberInk,
                                    ),
                                    SizedBox(width: 4),
                                    Text(
                                      'Khu vực nguy hiểm',
                                      style: TextStyle(
                                        fontSize: 12,
                                        fontWeight: FontWeight.w600,
                                        color: AppColors.amberInk,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                  ),
                ),

                const SizedBox(height: AppSpacing.x2),

                // 3. Connection status bar
                _ConnectionStatusBar(
                  camera: camera,
                  onRetry: () => ref.invalidate(cameraByIdProvider(cameraId)),
                ),

                const SizedBox(height: AppSpacing.x2),

                // 4. Action region for Decision Cards
                Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.x2,
                  ),
                  child: SizedBox(
                    key: const Key('decision_cards_region'),
                    width: double.infinity,
                    child: _buildDecisionSection(
                      context: context,
                      ref: ref,
                      cameraId: camera.cameraId,
                      eventAsync: eventAsync,
                    ),
                  ),
                ),

                const SizedBox(height: AppSpacing.x3),
              ],
            ),
          );
        },
      ),
    );
  }

  Widget _buildDecisionSection({
    required BuildContext context,
    required WidgetRef ref,
    required String cameraId,
    required AsyncValue<FallEvent?> eventAsync,
  }) {
    // 1. If explicit eventId passed and event loaded, use it
    final explicitEvent = eventAsync.value;
    if (explicitEvent != null) {
      return DecisionCards(event: explicitEvent);
    }

    // 2. Otherwise check if there is a pending event for this camera
    final pendingForCam = ref
        .watch(pendingEventForCameraProvider(cameraId))
        .value;
    if (pendingForCam != null) {
      return DecisionCards(event: pendingForCam);
    }

    // 3. Normal camera view without active events
    return Container(
      padding: const EdgeInsets.all(AppSpacing.x2),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
        border: Border.all(color: AppColors.graySurface),
      ),
      child: const Row(
        children: [
          Icon(Icons.shield_outlined, color: AppColors.primaryTeal),
          SizedBox(width: AppSpacing.x1),
          Expanded(
            child: Text(
              'Hệ thống đang giám sát trực tiếp. Không có cảnh báo té ngã cần xử lý.',
              style: TextStyle(fontSize: 13, color: AppColors.textSecondary),
            ),
          ),
        ],
      ),
    );
  }
}

class _ActiveEventStrip extends StatelessWidget {
  const _ActiveEventStrip({required this.eventAsync});

  final AsyncValue<FallEvent?> eventAsync;

  @override
  Widget build(BuildContext context) {
    return eventAsync.when(
      data: (event) {
        if (event == null) return const SizedBox.shrink();
        final isActive =
            event.status == FallEventStatus.pending ||
            event.status == FallEventStatus.needsHelp;
        if (!isActive) return const SizedBox.shrink();

        return Padding(
          padding: const EdgeInsets.fromLTRB(
            AppSpacing.x2,
            0,
            AppSpacing.x2,
            AppSpacing.x2,
          ),
          child: ActiveAlertBanner(event: event, onPressed: () {}),
        );
      },
      loading: () => const SizedBox.shrink(),
      error: (_, _) => const SizedBox.shrink(),
    );
  }
}

class _ConnectionStatusBar extends StatelessWidget {
  const _ConnectionStatusBar({required this.camera, required this.onRetry});

  final Camera camera;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final isOnline = camera.status == CameraStatus.online;
    final timeFormat = DateFormat('HH:mm - dd/MM/yyyy');

    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.x2),
      child: Container(
        padding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.x2,
          vertical: AppSpacing.x1,
        ),
        decoration: BoxDecoration(
          color: AppColors.surface,
          borderRadius: BorderRadius.circular(AppSpacing.controlRadius),
          border: Border.all(color: AppColors.graySurface),
        ),
        child: LayoutBuilder(
          builder: (context, constraints) {
            final useStackedLayout =
                constraints.maxWidth < 280 ||
                MediaQuery.textScalerOf(context).scale(1) > 1.5;

            if (useStackedLayout && !isOnline) {
              return Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  _StatusLabel(isOnline: isOnline),
                  if (camera.lastSnapshotAt != null) ...[
                    const SizedBox(height: AppSpacing.x1),
                    Text(
                      'Snapshot gần nhất: ${timeFormat.format(camera.lastSnapshotAt!.toLocal())}',
                      style: const TextStyle(
                        fontSize: 12,
                        color: AppColors.textSecondary,
                      ),
                    ),
                  ],
                  const SizedBox(height: AppSpacing.x1),
                  OutlinedButton(
                    onPressed: onRetry,
                    child: const Text('Thử lại'),
                  ),
                ],
              );
            }

            return Row(
              children: [
                Expanded(child: _StatusLabel(isOnline: isOnline)),
                if (!isOnline) ...[
                  if (camera.lastSnapshotAt != null)
                    Flexible(
                      child: Text(
                        'Snapshot gần nhất: ${timeFormat.format(camera.lastSnapshotAt!.toLocal())}',
                        style: const TextStyle(
                          fontSize: 12,
                          color: AppColors.textSecondary,
                        ),
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  const SizedBox(width: AppSpacing.x1),
                  OutlinedButton(
                    onPressed: onRetry,
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size(0, 36),
                      padding: const EdgeInsets.symmetric(horizontal: 12),
                    ),
                    child: const Text('Thử lại'),
                  ),
                ],
              ],
            );
          },
        ),
      ),
    );
  }
}

class _StatusLabel extends StatelessWidget {
  const _StatusLabel({required this.isOnline});

  final bool isOnline;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 10,
          height: 10,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: isOnline ? AppColors.greenAccent : AppColors.grayAccent,
          ),
        ),
        const SizedBox(width: AppSpacing.x1),
        Flexible(
          child: Text(
            isOnline ? 'Đang trực tiếp' : 'Mất kết nối',
            style: TextStyle(
              fontSize: 14,
              fontWeight: FontWeight.w600,
              color: isOnline ? AppColors.greenInk : AppColors.grayInk,
            ),
          ),
        ),
      ],
    );
  }
}
