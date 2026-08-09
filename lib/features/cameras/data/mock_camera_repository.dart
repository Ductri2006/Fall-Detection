import 'package:fall_detection_app/features/cameras/data/camera_repository.dart';
import 'package:fall_detection_app/features/cameras/domain/camera.dart';

class MockCameraRepository implements CameraRepository {
  static const _initialDelay = Duration(milliseconds: 250);

  static final List<Camera> _cameras = List.unmodifiable([
    Camera(
      cameraId: 'cam_01',
      name: 'Camera phòng ngủ',
      zoneId: 'zone_bedroom',
      zoneName: 'Phòng ngủ',
      isRestrictedZone: true,
      status: CameraStatus.online,
      lastSnapshotAt: DateTime.utc(2026, 8, 2, 14, 29),
    ),
    Camera(
      cameraId: 'cam_02',
      name: 'Camera phòng tắm',
      zoneId: 'zone_bathroom',
      zoneName: 'Phòng tắm',
      isRestrictedZone: true,
      status: CameraStatus.online,
      lastSnapshotAt: DateTime.utc(2026, 8, 2, 14, 30),
    ),
    Camera(
      cameraId: 'cam_03',
      name: 'Camera cầu thang',
      zoneId: 'zone_stairs',
      zoneName: 'Cầu thang',
      isRestrictedZone: true,
      status: CameraStatus.offline,
      lastSnapshotAt: DateTime.utc(2026, 8, 2, 14, 28),
    ),
    Camera(
      cameraId: 'cam_04',
      name: 'Camera phòng khách',
      zoneId: 'zone_living',
      zoneName: 'Phòng khách',
      isRestrictedZone: false,
      status: CameraStatus.online,
      lastSnapshotAt: DateTime.utc(2026, 8, 2, 14, 30),
    ),
    Camera(
      cameraId: 'cam_05',
      name: 'Camera hành lang',
      zoneId: 'zone_hall',
      zoneName: 'Hành lang',
      isRestrictedZone: false,
      status: CameraStatus.online,
      lastSnapshotAt: DateTime.utc(2026, 8, 2, 14, 29),
    ),
  ]);

  @override
  Future<Camera?> getCameraById(String cameraId) async {
    for (final camera in _cameras) {
      if (camera.cameraId == cameraId) {
        return camera;
      }
    }
    return null;
  }

  @override
  Stream<List<Camera>> watchCameras() async* {
    await Future<void>.delayed(_initialDelay);
    yield List.unmodifiable(_cameras);
  }
}
