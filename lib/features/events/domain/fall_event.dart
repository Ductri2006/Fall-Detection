enum FallEventStatus { pending, confirmedSafe, needsHelp, falseAlarm }

extension FallEventStatusLabel on FallEventStatus {
  String get label => switch (this) {
        FallEventStatus.pending => 'Đang chờ kiểm tra',
        FallEventStatus.confirmedSafe => 'Đã xác nhận an toàn',
        FallEventStatus.needsHelp => 'Cần trợ giúp',
        FallEventStatus.falseAlarm => 'Báo giả',
      };
}

class FallEvent {
  const FallEvent({
    required this.eventId,
    required this.cameraId,
    required this.zoneName,
    required this.timestamp,
    required this.confidence,
    required this.verified,
    required this.snapshotAssetPath,
    required this.status,
  });

  final String eventId;
  final String cameraId;
  final String zoneName;
  final DateTime timestamp;
  final double confidence;
  final bool verified;
  final String snapshotAssetPath;
  final FallEventStatus status;

  FallEvent copyWith({FallEventStatus? status}) => FallEvent(
        eventId: eventId,
        cameraId: cameraId,
        zoneName: zoneName,
        timestamp: timestamp,
        confidence: confidence,
        verified: verified,
        snapshotAssetPath: snapshotAssetPath,
        status: status ?? this.status,
      );
}
