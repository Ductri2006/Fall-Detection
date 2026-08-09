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

  static const _placeholderText = 'Hình ảnh không khả dụng';
  static const _placeholderStyle = TextStyle(
    fontSize: 12,
    color: AppColors.grayInk,
  );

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
                    return _buildPlaceholder(context);
                  },
                )
              : _buildPlaceholder(context),
        ),
      ),
    );
  }

  Widget _buildPlaceholder(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final effectiveTextStyle = DefaultTextStyle.of(
          context,
        ).style.merge(_placeholderStyle);
        final textPainter = TextPainter(
          text: TextSpan(text: _placeholderText, style: effectiveTextStyle),
          textDirection: Directionality.of(context),
          textScaler: MediaQuery.textScalerOf(context),
        )..layout(maxWidth: constraints.maxWidth);
        final showDecorativeIcon =
            constraints.maxHeight >= 36 + 4 + textPainter.height;

        return Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              if (showDecorativeIcon) ...[
                const Icon(
                  Icons.videocam_off_outlined,
                  size: 36,
                  color: AppColors.grayAccent,
                ),
                const SizedBox(height: 4),
              ],
              const Text(_placeholderText, style: _placeholderStyle),
            ],
          ),
        );
      },
    );
  }
}
