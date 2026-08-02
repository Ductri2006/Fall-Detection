import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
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

  test('copyWith changes only the event status', () {
    final updated = event.copyWith(status: FallEventStatus.needsHelp);

    expect(updated.status, FallEventStatus.needsHelp);
    expect(updated.eventId, event.eventId);
    expect(updated.cameraId, event.cameraId);
    expect(updated.zoneName, event.zoneName);
    expect(updated.timestamp, event.timestamp);
    expect(updated.confidence, event.confidence);
    expect(updated.verified, event.verified);
    expect(updated.snapshotAssetPath, event.snapshotAssetPath);
  });

  test('event statuses expose exact Vietnamese labels', () {
    expect(FallEventStatus.pending.label, 'Đang chờ kiểm tra');
    expect(FallEventStatus.needsHelp.label, 'Cần trợ giúp');
    expect(FallEventStatus.confirmedSafe.label, 'Đã xác nhận an toàn');
    expect(FallEventStatus.falseAlarm.label, 'Báo giả');
  });
}
