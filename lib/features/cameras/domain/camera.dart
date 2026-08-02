enum CameraStatus { online, offline }

class Camera {
  Camera({
    required this.cameraId,
    required this.name,
    required this.zoneId,
    required this.zoneName,
    required this.isRestrictedZone,
    required this.status,
    this.lastSnapshotAssetPath,
    DateTime? lastSnapshotAt,
  }) : lastSnapshotAt = lastSnapshotAt?.toUtc();

  final String cameraId;
  final String name;
  final String zoneId;
  final String zoneName;
  final bool isRestrictedZone;
  final CameraStatus status;
  final String? lastSnapshotAssetPath;
  final DateTime? lastSnapshotAt;
}
