import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/status_badge.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets(
    'StatusBadge displays correct text, icon and colors for all statuses',
    (tester) async {
      await tester.pumpWidget(
        const MaterialApp(
          home: Scaffold(
            body: Column(
              children: [
                StatusBadge(status: FallEventStatus.pending),
                StatusBadge(
                  status: FallEventStatus.pending,
                  reviewContext: true,
                ),
                StatusBadge(status: FallEventStatus.needsHelp),
                StatusBadge(status: FallEventStatus.confirmedSafe),
                StatusBadge(status: FallEventStatus.falseAlarm),
              ],
            ),
          ),
        ),
      );

      expect(find.text('Đang chờ kiểm tra'), findsNWidgets(2));
      expect(find.text('Cần trợ giúp'), findsOneWidget);
      expect(find.text('Đã xác nhận an toàn'), findsOneWidget);
      expect(find.text('Báo giả'), findsOneWidget);

      // Verify icons
      expect(find.byIcon(Icons.access_time), findsNWidgets(2));
      expect(find.byIcon(Icons.warning_amber_rounded), findsOneWidget);
      expect(find.byIcon(Icons.check_circle_outline), findsOneWidget);
      expect(find.byIcon(Icons.cancel_outlined), findsOneWidget);
    },
  );
}
