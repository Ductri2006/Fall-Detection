import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:fall_detection_app/core/theme/app_spacing.dart';
import 'package:fall_detection_app/core/widgets/app_async_view.dart';
import 'package:fall_detection_app/features/cameras/application/camera_providers.dart';
import 'package:fall_detection_app/features/cameras/domain/camera.dart';
import 'package:fall_detection_app/features/cameras/presentation/widgets/camera_card.dart';
import 'package:fall_detection_app/features/events/application/event_providers.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/active_alert_banner.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final activeEventsAsync = ref.watch(activeEventsProvider);
    final camerasAsync = ref.watch(camerasProvider);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Warm Guardian'),
        actions: [
          // Active event count badge
          _ActiveEventBadge(activeEventsAsync: activeEventsAsync),
          const SizedBox(width: AppSpacing.x1),
        ],
      ),
      body: CustomScrollView(
        slivers: [
          // 1. Active alert banner (first active event)
          _ActiveAlertSection(activeEventsAsync: activeEventsAsync),

          // 2. Camera health summary
          _CameraHealthSection(camerasAsync: camerasAsync),

          // 3. Responsive camera grid with "Xem tất cả" header
          _CameraGridSection(camerasAsync: camerasAsync),
        ],
      ),
    );
  }
}

/// Notification badge showing the number of active events.
class _ActiveEventBadge extends StatelessWidget {
  const _ActiveEventBadge({required this.activeEventsAsync});

  final AsyncValue<List<FallEvent>> activeEventsAsync;

  @override
  Widget build(BuildContext context) {
    return activeEventsAsync.when(
      data: (events) {
        if (events.isEmpty) return const SizedBox.shrink();
        return Padding(
          padding: const EdgeInsets.only(right: 4),
          child: Badge(
            label: Text('${events.length}'),
            backgroundColor: AppColors.redAccent,
            child: const Icon(Icons.notifications_outlined),
          ),
        );
      },
      loading: () => const SizedBox.shrink(),
      error: (_, _) => const SizedBox.shrink(),
    );
  }
}

/// Sliver showing the first active event as an ActiveAlertBanner.
class _ActiveAlertSection extends StatelessWidget {
  const _ActiveAlertSection({required this.activeEventsAsync});

  final AsyncValue<List<FallEvent>> activeEventsAsync;

  @override
  Widget build(BuildContext context) {
    return activeEventsAsync.when(
      data: (events) {
        if (events.isEmpty) {
          return const SliverToBoxAdapter(child: SizedBox.shrink());
        }
        final first = events.first;
        return SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(
              AppSpacing.x2,
              AppSpacing.x2,
              AppSpacing.x2,
              AppSpacing.x1,
            ),
            child: ActiveAlertBanner(
              event: first,
              onPressed: () {
                context.push(
                  '/cameras/${first.cameraId}/live?eventId=${first.eventId}',
                );
              },
            ),
          ),
        );
      },
      loading: () => const SliverToBoxAdapter(child: SizedBox.shrink()),
      error: (_, _) => const SliverToBoxAdapter(child: SizedBox.shrink()),
    );
  }
}

/// Sliver showing camera health summary.
class _CameraHealthSection extends StatelessWidget {
  const _CameraHealthSection({required this.camerasAsync});

  final AsyncValue<List<Camera>> camerasAsync;

  @override
  Widget build(BuildContext context) {
    return SliverToBoxAdapter(
      child: AppAsyncView<List<Camera>>(
        value: camerasAsync,
        builder: (cameras) {
          final online =
              cameras.where((c) => c.status == CameraStatus.online).length;
          final offline =
              cameras.where((c) => c.status == CameraStatus.offline).toList();

          return Padding(
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.x2,
              vertical: AppSpacing.x1,
            ),
            child: Container(
              padding: const EdgeInsets.all(AppSpacing.x2),
              decoration: BoxDecoration(
                color: AppColors.surface,
                borderRadius: BorderRadius.circular(AppSpacing.controlRadius),
                border: Border.all(
                  color: AppColors.graySurface,
                ),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Icon(
                        Icons.videocam,
                        size: 20,
                        color: online == cameras.length
                            ? AppColors.greenAccent
                            : AppColors.grayAccent,
                      ),
                      const SizedBox(width: AppSpacing.x1),
                      Flexible(
                        child: Text(
                          '$online/${cameras.length} camera hoạt động',
                          style: const TextStyle(
                            fontSize: 15,
                            fontWeight: FontWeight.w600,
                            color: AppColors.textPrimary,
                          ),
                        ),
                      ),
                    ],
                  ),
                  if (offline.isNotEmpty) ...[
                    const SizedBox(height: 6),
                    Text(
                      '${offline.length} camera mất kết nối — ${offline.map((c) => c.zoneName).join(', ')}',
                      style: const TextStyle(
                        fontSize: 13,
                        color: AppColors.grayInk,
                      ),
                    ),
                  ],
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}

/// Sliver showing responsive camera grid with "Xem tất cả" header.
class _CameraGridSection extends StatelessWidget {
  const _CameraGridSection({required this.camerasAsync});

  final AsyncValue<List<Camera>> camerasAsync;

  @override
  Widget build(BuildContext context) {
    return camerasAsync.when(
      data: (cameras) {
        return SliverMainAxisGroup(
          slivers: [
            // Section header with "Xem tất cả"
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(
                  AppSpacing.x2,
                  AppSpacing.x1,
                  AppSpacing.x2,
                  AppSpacing.x1,
                ),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Camera',
                      style: TextStyle(
                        fontSize: 18,
                        fontWeight: FontWeight.w700,
                        color: AppColors.textPrimary,
                      ),
                    ),
                    TextButton(
                      onPressed: () => context.go('/cameras'),
                      child: const Text('Xem tất cả'),
                    ),
                  ],
                ),
              ),
            ),
            // Responsive grid
            SliverPadding(
              padding: const EdgeInsets.symmetric(horizontal: AppSpacing.x2),
              sliver: _ResponsiveCameraGrid(cameras: cameras),
            ),
            // Bottom padding
            const SliverToBoxAdapter(
              child: SizedBox(height: AppSpacing.x3),
            ),
          ],
        );
      },
      loading: () => const SliverToBoxAdapter(
        child: Center(child: CircularProgressIndicator()),
      ),
      error: (error, _) => SliverToBoxAdapter(
        child: Center(child: Text('Lỗi: $error')),
      ),
    );
  }
}

/// Responsive camera grid: 2 columns on wide screens, 1 column on narrow.
class _ResponsiveCameraGrid extends StatelessWidget {
  const _ResponsiveCameraGrid({required this.cameras});

  final List<Camera> cameras;

  @override
  Widget build(BuildContext context) {
    // Use MediaQuery for responsive logic since we're in sliver context.
    final screenWidth = MediaQuery.sizeOf(context).width;
    final textScale = MediaQuery.textScalerOf(context).scale(1.0);
    // Account for horizontal padding (AppSpacing.x2 * 2 = 32)
    final availableWidth = screenWidth - 32;
    final useOneColumn = availableWidth < 400 || textScale > 1.5;

    if (useOneColumn) {
      return SliverList(
        delegate: SliverChildBuilderDelegate(
          (context, index) {
            final camera = cameras[index];
            return Padding(
              padding: EdgeInsets.only(
                bottom: index < cameras.length - 1 ? AppSpacing.x1 : 0,
              ),
              child: CameraCard(
                camera: camera,
                isCompact: true,
                onTap: () {
                  context.push('/cameras/${camera.cameraId}/live');
                },
              ),
            );
          },
          childCount: cameras.length,
        ),
      );
    }

    return SliverGrid(
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: 2,
        mainAxisSpacing: AppSpacing.x1,
        crossAxisSpacing: AppSpacing.x1,
        childAspectRatio: 0.85,
      ),
      delegate: SliverChildBuilderDelegate(
        (context, index) {
          final camera = cameras[index];
          return CameraCard(
            camera: camera,
            onTap: () {
              context.push('/cameras/${camera.cameraId}/live');
            },
          );
        },
        childCount: cameras.length,
      ),
    );
  }
}
