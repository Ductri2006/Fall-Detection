import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:fall_detection_app/core/theme/app_spacing.dart';
import 'package:fall_detection_app/core/widgets/snapshot_fallback.dart';
import 'package:fall_detection_app/features/cameras/domain/camera.dart';
import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

class CameraCard extends StatelessWidget {
  const CameraCard({
    required this.camera,
    required this.onTap,
    this.isCompact = false,
    super.key,
  });

  final Camera camera;
  final VoidCallback onTap;
  final bool isCompact;

  @override
  Widget build(BuildContext context) {
    final isOnline = camera.status == CameraStatus.online;
    final timeFormat = DateFormat('HH:mm');

    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.x2),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Stack(
                children: [
                  SnapshotFallback(
                    assetPath: camera.lastSnapshotAssetPath,
                    borderRadius: 12,
                  ),
                  if (camera.isRestrictedZone)
                    Positioned(
                      top: 8,
                      left: 8,
                      child: Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 8,
                          vertical: 4,
                        ),
                        decoration: BoxDecoration(
                          color: AppColors.amberSurface,
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(
                            color: AppColors.amberAccent.withValues(alpha: 0.5),
                          ),
                        ),
                        child: Semantics(
                          container: true,
                          label: 'Khu vực nguy hiểm',
                          child: const Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Icon(
                                Icons.shield_outlined,
                                size: 12,
                                color: AppColors.amberInk,
                              ),
                              SizedBox(width: 4),
                              Text(
                                'Khu vực nguy hiểm',
                                style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w600,
                                  color: AppColors.amberInk,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                ],
              ),
              const SizedBox(height: AppSpacing.x1),
              Row(
                children: [
                  Expanded(
                    child: Text(
                      camera.name,
                      style: const TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w600,
                        color: AppColors.textPrimary,
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  const SizedBox(width: 8),
                  _buildStatusDot(isOnline),
                ],
              ),
              const SizedBox(height: 2),
              Wrap(
                spacing: 0,
                runSpacing: 2,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Text(
                    isOnline ? 'Hoạt động' : 'Mất kết nối',
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w500,
                      color: isOnline ? AppColors.greenInk : AppColors.grayInk,
                    ),
                  ),
                  if (camera.lastSnapshotAt != null) ...[
                    Text(
                      ' • ${timeFormat.format(camera.lastSnapshotAt!.toLocal())}',
                      style: const TextStyle(
                        fontSize: 13,
                        color: AppColors.textSecondary,
                      ),
                    ),
                  ],
                ],
              ),
              if (!isOnline) ...[
                const SizedBox(height: 4),
                const Text(
                  'Kiểm tra nguồn điện',
                  style: TextStyle(fontSize: 12, color: AppColors.grayAccent),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildStatusDot(bool isOnline) {
    return Container(
      width: 10,
      height: 10,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: isOnline ? AppColors.greenAccent : AppColors.grayAccent,
      ),
    );
  }
}
