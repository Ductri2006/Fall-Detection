import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:flutter/material.dart';

class StatusBadge extends StatelessWidget {
  const StatusBadge({
    required this.status,
    this.reviewContext = false,
    super.key,
  });

  final FallEventStatus status;
  final bool reviewContext;

  @override
  Widget build(BuildContext context) {
    final (surfaceColor, inkColor, accentColor, icon) = switch (status) {
      FallEventStatus.pending =>
        reviewContext
            ? (
                AppColors.amberSurface,
                AppColors.amberInk,
                AppColors.amberAccent,
                Icons.access_time,
              )
            : (
                AppColors.redSurfacePending,
                AppColors.redInk,
                AppColors.redAccent,
                Icons.access_time,
              ),
      FallEventStatus.needsHelp => (
        AppColors.redSurfaceHelp,
        AppColors.redInk,
        AppColors.redAccent,
        Icons.warning_amber_rounded,
      ),
      FallEventStatus.confirmedSafe => (
        AppColors.greenSurface,
        AppColors.greenInk,
        AppColors.greenAccent,
        Icons.check_circle_outline,
      ),
      FallEventStatus.falseAlarm => (
        AppColors.graySurface,
        AppColors.grayInk,
        AppColors.grayAccent,
        Icons.cancel_outlined,
      ),
    };

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: surfaceColor,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: accentColor.withValues(alpha: 0.4), width: 1),
      ),
      child: Wrap(
        spacing: 6,
        runSpacing: 2,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          Icon(icon, size: 14, color: inkColor),
          Text(
            status.label,
            style: TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w600,
              color: inkColor,
            ),
          ),
        ],
      ),
    );
  }
}
