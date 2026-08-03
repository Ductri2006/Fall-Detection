import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:flutter/material.dart';

class SnapshotFallback extends StatelessWidget {
  const SnapshotFallback({
    this.assetPath,
    this.aspectRatio = 16 / 9,
    this.borderRadius = 12.0,
    super.key,
  });

  final String? assetPath;
  final double aspectRatio;
  final double borderRadius;

  @override
  Widget build(BuildContext context) {
    final hasAsset = assetPath != null && assetPath!.trim().isNotEmpty;

    return AspectRatio(
      aspectRatio: aspectRatio,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(borderRadius),
        child: Container(
          color: AppColors.graySurface,
          child: hasAsset
              ? Image.asset(
                  assetPath!,
                  fit: BoxFit.cover,
                  errorBuilder: (context, error, stackTrace) {
                    return _buildPlaceholder();
                  },
                )
              : _buildPlaceholder(),
        ),
      ),
    );
  }

  Widget _buildPlaceholder() {
    return const Center(
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(
            Icons.videocam_off_outlined,
            size: 36,
            color: AppColors.grayAccent,
          ),
          SizedBox(height: 4),
          Text(
            'Hình ảnh không khả dụng',
            style: TextStyle(fontSize: 12, color: AppColors.grayInk),
          ),
        ],
      ),
    );
  }
}
