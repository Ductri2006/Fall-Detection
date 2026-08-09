import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:fall_detection_app/core/theme/app_spacing.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:flutter/material.dart';

class ActiveAlertBanner extends StatelessWidget {
  const ActiveAlertBanner({
    required this.event,
    required this.onPressed,
    super.key,
  });

  final FallEvent event;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final isNeedsHelp = event.status == FallEventStatus.needsHelp;
    final backgroundColor = isNeedsHelp
        ? AppColors.redSurfaceHelp
        : AppColors.redSurfacePending;

    final title = isNeedsHelp
        ? 'Đang cần hỗ trợ tại ${event.zoneName}'
        : 'Phát hiện té ngã tại ${event.zoneName}';

    final actionLabel = isNeedsHelp ? 'Xử lý khẩn cấp' : 'Kiểm tra ngay';

    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        color: backgroundColor,
        borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
        border: const Border(
          left: BorderSide(color: AppColors.redAccent, width: 6),
        ),
        boxShadow: [
          BoxShadow(
            color: AppColors.redAccent.withValues(alpha: 0.1),
            blurRadius: 8,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Semantics(
        container: true,
        button: true,
        label: '$title. $actionLabel.',
        hint: 'Nhấn để xem trực tiếp camera và xử lý',
        child: Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: onPressed,
            borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.x2),
              child: LayoutBuilder(
                builder: (context, constraints) {
                  final showButton = constraints.maxWidth > 340;
                  return Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.all(10),
                        decoration: const BoxDecoration(
                          color: AppColors.redAccent,
                          shape: BoxShape.circle,
                        ),
                        child: const Icon(
                          Icons.warning_rounded,
                          color: Colors.white,
                          size: 24,
                        ),
                      ),
                      const SizedBox(width: AppSpacing.x2),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              title,
                              style: const TextStyle(
                                fontSize: 16,
                                fontWeight: FontWeight.w600,
                                color: AppColors.redInk,
                                height: 1.3,
                              ),
                            ),
                            const SizedBox(height: 2),
                            const Text(
                              'Nhấn để xem trực tiếp camera và xử lý',
                              style: TextStyle(
                                fontSize: 13,
                                color: AppColors.redInk,
                                height: 1.3,
                              ),
                            ),
                          ],
                        ),
                      ),
                      if (showButton) ...[
                        const SizedBox(width: AppSpacing.x1),
                        FilledButton(
                          onPressed: onPressed,
                          style: FilledButton.styleFrom(
                            backgroundColor: AppColors.redAccent,
                            foregroundColor: Colors.white,
                            minimumSize: const Size(
                              0,
                              AppSpacing.minTouchTarget,
                            ),
                            padding: const EdgeInsets.symmetric(horizontal: 14),
                          ),
                          child: Text(actionLabel),
                        ),
                      ],
                    ],
                  );
                },
              ),
            ),
          ),
        ),
      ),
    );
  }
}
