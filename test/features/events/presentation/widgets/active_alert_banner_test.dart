import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/active_alert_banner.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('ActiveAlertBanner pending displays red active banner copy', (
    tester,
  ) async {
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
          body: ActiveAlertBanner(event: event, onPressed: () => tapped = true),
        ),
      ),
    );

    expect(find.text('Phát hiện té ngã tại Phòng tắm'), findsOneWidget);
    expect(find.text('Kiểm tra ngay'), findsOneWidget);

    await tester.tap(find.byType(ActiveAlertBanner));
    expect(tapped, isTrue);
  });

  testWidgets('ActiveAlertBanner needsHelp displays urgent help copy', (
    tester,
  ) async {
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
  });
}
