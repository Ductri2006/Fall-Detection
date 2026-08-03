import 'package:fall_detection_app/core/theme/app_spacing.dart';
import 'package:fall_detection_app/core/widgets/app_async_view.dart';
import 'package:fall_detection_app/core/widgets/empty_state.dart';
import 'package:fall_detection_app/features/cameras/application/camera_providers.dart';
import 'package:fall_detection_app/features/cameras/domain/camera.dart';
import 'package:fall_detection_app/features/cameras/presentation/widgets/camera_card.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

class CameraListScreen extends ConsumerWidget {
  const CameraListScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final camerasAsync = ref.watch(camerasProvider);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Danh sách camera'),
      ),
      body: AppAsyncView<List<Camera>>(
        value: camerasAsync,
        onRetry: () => ref.invalidate(camerasProvider),
        builder: (cameras) {
          if (cameras.isEmpty) {
            return const EmptyState(
              title: 'Chưa có camera nào',
              message:
                  'Nếu bạn mới cài đặt hệ thống, vui lòng liên hệ đội ngũ kỹ thuật để được hỗ trợ kết nối.',
              icon: Icons.videocam_off_outlined,
            );
          }

          final screenWidth = MediaQuery.sizeOf(context).width;
          final textScale = MediaQuery.textScalerOf(context).scale(1.0);
          final availableWidth = screenWidth - 32;
          final useOneColumn = availableWidth < 400 || textScale > 1.5;

          return CustomScrollView(
            slivers: [
              SliverPadding(
                padding: const EdgeInsets.symmetric(
                  horizontal: AppSpacing.x2,
                  vertical: AppSpacing.x1,
                ),
                sliver: useOneColumn
                    ? _CameraSliverList(cameras: cameras)
                    : _CameraSliverGrid(cameras: cameras),
              ),
              const SliverToBoxAdapter(
                child: SizedBox(height: AppSpacing.x3),
              ),
            ],
          );
        },
      ),
    );
  }
}

class _CameraSliverList extends StatelessWidget {
  const _CameraSliverList({required this.cameras});

  final List<Camera> cameras;

  @override
  Widget build(BuildContext context) {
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
}

class _CameraSliverGrid extends StatelessWidget {
  const _CameraSliverGrid({required this.cameras});

  final List<Camera> cameras;

  @override
  Widget build(BuildContext context) {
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
