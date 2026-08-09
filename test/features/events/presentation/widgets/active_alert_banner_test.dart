import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/active_alert_banner.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets(
    'ActiveAlertBanner pending uses redSurfacePending plus 6dp redAccent left border',
    (tester) async {
      final event = FallEvent(
        eventId: 'evt_001',
        cameraId: 'cam_02',
        zoneName: 'Phòng tắm',
        timestamp: DateTime(2026, 8, 2, 14, 30),
        confidence: 0.92,
        verified: true,
        snapshotAssetPath: 'assets/mock/bathroom.png',
        status: FallEventStatus.pending,
      );

      var tapped = false;

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: ActiveAlertBanner(
              event: event,
              onPressed: () => tapped = true,
            ),
          ),
        ),
      );

      expect(find.text('Phát hiện té ngã tại Phòng tắm'), findsOneWidget);
      expect(find.text('Kiểm tra ngay'), findsOneWidget);

      final container = tester.widget<Container>(
        find.descendant(
          of: find.byType(ActiveAlertBanner),
          matching: find.byType(Container).first,
        ),
      );
      final decoration = container.decoration as BoxDecoration;
      expect(decoration.color, AppColors.redSurfacePending);

      final border = decoration.border as Border;
      expect(border.left.color, AppColors.redAccent);
      expect(border.left.width, 6.0);

      await tester.tap(find.byType(ActiveAlertBanner));
      expect(tapped, isTrue);
    },
  );

  testWidgets(
    'ActiveAlertBanner needsHelp uses redSurfaceHelp plus 6dp redAccent left border',
    (tester) async {
      final event = FallEvent(
        eventId: 'evt_003',
        cameraId: 'cam_03',
        zoneName: 'Cầu thang',
        timestamp: DateTime(2026, 8, 2, 9, 0),
        confidence: 0.95,
        verified: true,
        snapshotAssetPath: 'assets/mock/stairs.png',
        status: FallEventStatus.needsHelp,
      );

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: ActiveAlertBanner(event: event, onPressed: () {}),
          ),
        ),
      );

      expect(find.text('Đang cần hỗ trợ tại Cầu thang'), findsOneWidget);
      expect(find.text('Xử lý khẩn cấp'), findsOneWidget);

      final container = tester.widget<Container>(
        find.descendant(
          of: find.byType(ActiveAlertBanner),
          matching: find.byType(Container).first,
        ),
      );
      final decoration = container.decoration as BoxDecoration;
      expect(decoration.color, AppColors.redSurfaceHelp);

      final border = decoration.border as Border;
      expect(border.left.color, AppColors.redAccent);
      expect(border.left.width, 6.0);
    },
  );
}
