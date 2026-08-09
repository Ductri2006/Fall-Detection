import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/status_badge.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('wraps status labels at 320dp and text scale 2.0', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 800);
    tester.view.devicePixelRatio = 1;
    tester.platformDispatcher.textScaleFactorTestValue = 2.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);

    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: SizedBox(
            width: 234,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                StatusBadge(status: FallEventStatus.pending),
                StatusBadge(status: FallEventStatus.needsHelp),
                StatusBadge(status: FallEventStatus.confirmedSafe),
                StatusBadge(status: FallEventStatus.falseAlarm),
              ],
            ),
          ),
        ),
      ),
    );

    expect(find.text('Đã xác nhận an toàn'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
    'StatusBadge exposes status text and icon semantics for all statuses',
    (tester) async {
      await tester.pumpWidget(
        const MaterialApp(
          home: Scaffold(
            body: Column(
              children: [
                StatusBadge(status: FallEventStatus.pending),
                StatusBadge(status: FallEventStatus.needsHelp),
                StatusBadge(status: FallEventStatus.confirmedSafe),
                StatusBadge(status: FallEventStatus.falseAlarm),
              ],
            ),
          ),
        ),
      );

      expect(find.text('Đang chờ kiểm tra'), findsOneWidget);
      expect(find.text('Cần trợ giúp'), findsOneWidget);
      expect(find.text('Đã xác nhận an toàn'), findsOneWidget);
      expect(find.text('Báo giả'), findsOneWidget);

      expect(find.byIcon(Icons.access_time), findsOneWidget);
      expect(find.byIcon(Icons.warning_amber_rounded), findsOneWidget);
      expect(find.byIcon(Icons.check_circle_outline), findsOneWidget);
      expect(find.byIcon(Icons.cancel_outlined), findsOneWidget);
    },
  );

  testWidgets(
    'StatusBadge pending badge uses amber in reviewContext (History/Detail) and red in active context',
    (tester) async {
      await tester.pumpWidget(
        const MaterialApp(
          home: Scaffold(
            body: Column(
              children: [
                StatusBadge(
                  key: Key('active_pending'),
                  status: FallEventStatus.pending,
                  reviewContext: false,
                ),
                StatusBadge(
                  key: Key('review_pending'),
                  status: FallEventStatus.pending,
                  reviewContext: true,
                ),
              ],
            ),
          ),
        ),
      );

      final activeBadge = tester.widget<Container>(
        find.descendant(
          of: find.byKey(const Key('active_pending')),
          matching: find.byType(Container),
        ),
      );
      final activeDecoration = activeBadge.decoration as BoxDecoration;
      expect(activeDecoration.color, AppColors.redSurfacePending);

      final reviewBadge = tester.widget<Container>(
        find.descendant(
          of: find.byKey(const Key('review_pending')),
          matching: find.byType(Container),
        ),
      );
      final reviewDecoration = reviewBadge.decoration as BoxDecoration;
      expect(reviewDecoration.color, AppColors.amberSurface);
    },
  );
}
